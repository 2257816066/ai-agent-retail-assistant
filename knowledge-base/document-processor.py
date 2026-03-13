"""
文档处理脚本
功能：文档解析、清洗、分块、元数据标注、向量化
"""

import os
import re
import json
import hashlib
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from pathlib import Path
import logging

# 文档解析库
import pdfplumber
from docx import Document
import pandas as pd

# 向量化和数据库
from sentence_transformers import SentenceTransformer
import weaviate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class DocumentChunk:
    """文档分块"""
    chunk_id: str
    content: str
    doc_id: str
    doc_name: str
    doc_type: str
    chunk_index: int
    total_chunks: int
    section: str
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None


class DocumentParser:
    """文档解析器"""
    
    @staticmethod
    def parse_pdf(file_path: str) -> str:
        """解析PDF"""
        text = ""
        try:
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
        except Exception as e:
            logger.error(f"PDF解析失败 {file_path}: {str(e)}")
        return text
    
    @staticmethod
    def parse_docx(file_path: str) -> str:
        """解析Word"""
        try:
            doc = Document(file_path)
            return "\n".join([paragraph.text for paragraph in doc.paragraphs])
        except Exception as e:
            logger.error(f"DOCX解析失败 {file_path}: {str(e)}")
            return ""
    
    @staticmethod
    def parse_txt(file_path: str) -> str:
        """解析文本"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except UnicodeDecodeError:
            # 尝试其他编码
            with open(file_path, 'r', encoding='gbk') as f:
                return f.read()
    
    @staticmethod
    def parse_excel(file_path: str) -> str:
        """解析Excel为文本"""
        try:
            df = pd.read_excel(file_path)
            return df.to_string(index=False)
        except Exception as e:
            logger.error(f"Excel解析失败 {file_path}: {str(e)}")
            return ""
    
    @classmethod
    def parse(cls, file_path: str) -> str:
        """自动识别文件类型并解析"""
        ext = Path(file_path).suffix.lower()
        
        parsers = {
            '.pdf': cls.parse_pdf,
            '.docx': cls.parse_docx,
            '.txt': cls.parse_txt,
            '.md': cls.parse_txt,
            '.xlsx': cls.parse_excel,
            '.xls': cls.parse_excel
        }
        
        parser = parsers.get(ext)
        if parser:
            return parser(file_path)
        else:
            logger.warning(f"不支持的文件类型: {ext}")
            return ""


class TextCleaner:
    """文本清洗"""
    
    @staticmethod
    def clean(text: str) -> str:
        """清洗文本"""
        # 移除多余空白
        text = re.sub(r'\s+', ' ', text)
        
        # 移除页眉页脚常见模式
        text = re.sub(r'第\s*\d+\s*页', '', text)
        text = re.sub(r'Page\s*\d+\s*of\s*\d+', '', text)
        
        # 移除特殊字符
        text = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f]', '', text)
        
        # 统一换行
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # 移除连续空行
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        return text.strip()


class ChunkingStrategy:
    """分块策略"""
    
    @staticmethod
    def fixed_size(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
        """固定长度分块"""
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            chunks.append(chunk)
            start = end - overlap
        
        return chunks
    
    @staticmethod
    def by_paragraph(text: str, max_size: int = 500) -> List[str]:
        """按段落分块"""
        paragraphs = text.split('\n\n')
        chunks = []
        current_chunk = ""
        
        for para in paragraphs:
            if len(current_chunk) + len(para) < max_size:
                current_chunk += para + "\n\n"
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = para + "\n\n"
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
    
    @staticmethod
    def by_section(text: str, section_markers: List[str] = None) -> List[Dict[str, str]]:
        """按章节分块"""
        if section_markers is None:
            section_markers = [
                r'第[一二三四五六七八九十\d]+章',
                r'第\d+节',
                r'\d+\.\s+',
                r'[一二三四五六七八九十]、'
            ]
        
        pattern = '|'.join(f'({m})' for m in section_markers)
        parts = re.split(f'(?={pattern})', text)
        
        chunks = []
        for i, part in enumerate(parts):
            if part.strip():
                # 提取章节标题
                title_match = re.match(pattern, part)
                title = title_match.group(0) if title_match else f"Section_{i}"
                
                chunks.append({
                    "title": title,
                    "content": part.strip()
                })
        
        return chunks


class DocumentProcessor:
    """文档处理器"""
    
    def __init__(
        self,
        embedding_model: str = "BAAI/bge-large-zh",
        chunk_size: int = 500,
        chunk_overlap: int = 100,
        weaviate_url: str = "http://localhost:8080"
    ):
        self.embedding_model = SentenceTransformer(embedding_model)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        
        # 连接Weaviate
        self.weaviate_client = weaviate.Client(weaviate_url)
        
        logger.info(f"文档处理器初始化完成，模型: {embedding_model}")
    
    def process_document(
        self,
        file_path: str,
        doc_type: str = "",
        department: str = "",
        **metadata
    ) -> List[DocumentChunk]:
        """
        处理单个文档
        
        Args:
            file_path: 文档路径
            doc_type: 文档类型（员工手册、维修SOP等）
            department: 所属部门
            **metadata: 其他元数据
        
        Returns:
            分块后的文档块列表
        """
        
        # 1. 解析文档
        logger.info(f"解析文档: {file_path}")
        raw_text = DocumentParser.parse(file_path)
        
        if not raw_text:
            logger.warning(f"文档为空或解析失败: {file_path}")
            return []
        
        # 2. 清洗文本
        cleaned_text = TextCleaner.clean(raw_text)
        
        # 3. 分块
        doc_name = Path(file_path).stem
        doc_id = hashlib.md5(file_path.encode()).hexdigest()[:12]
        
        # 尝试按章节分块
        sections = ChunkingStrategy.by_section(cleaned_text)
        
        if len(sections) < 2:
            # 章节分块效果不佳，使用固定长度
            chunks_content = ChunkingStrategy.fixed_size(
                cleaned_text,
                self.chunk_size,
                self.chunk_overlap
            )
            sections = [{"title": f"Chunk_{i}", "content": c} for i, c in enumerate(chunks_content)]
        
        # 4. 创建文档块
        chunks = []
        for i, section in enumerate(sections):
            chunk_id = f"{doc_id}_{i}"
            
            chunk = DocumentChunk(
                chunk_id=chunk_id,
                content=section["content"],
                doc_id=doc_id,
                doc_name=doc_name,
                doc_type=doc_type,
                chunk_index=i,
                total_chunks=len(sections),
                section=section["title"],
                metadata={
                    "department": department,
                    "file_path": file_path,
                    **metadata
                }
            )
            
            chunks.append(chunk)
        
        logger.info(f"文档分块完成: {len(chunks)} 块")
        return chunks
    
    def generate_embeddings(self, chunks: List[DocumentChunk]) -> List[DocumentChunk]:
        """生成向量嵌入"""
        logger.info("生成向量嵌入...")
        
        texts = [chunk.content for chunk in chunks]
        embeddings = self.embedding_model.encode(texts, show_progress_bar=True)
        
        for chunk, embedding in zip(chunks, embeddings):
            chunk.embedding = embedding.tolist()
        
        return chunks
    
    def save_to_weaviate(self, chunks: List[DocumentChunk], class_name: str = "Document"):
        """保存到向量数据库"""
        logger.info(f"保存到Weaviate: {len(chunks)} 块")
        
        # 检查class是否存在
        if not self.weaviate_client.schema.exists(class_name):
            # 创建schema
            schema = {
                "class": class_name,
                "description": "文档知识库",
                "vectorizer": "none",  # 使用外部向量
                "properties": [
                    {"name": "chunk_id", "dataType": ["text"]},
                    {"name": "content", "dataType": ["text"]},
                    {"name": "doc_id", "dataType": ["text"]},
                    {"name": "doc_name", "dataType": ["text"]},
                    {"name": "doc_type", "dataType": ["text"]},
                    {"name": "section", "dataType": ["text"]},
                    {"name": "chunk_index", "dataType": ["int"]},
                    {"name": "total_chunks", "dataType": ["int"]},
                    {"name": "department", "dataType": ["text"]},
                    {"name": "metadata", "dataType": ["text"]}  # JSON字符串
                ]
            }
            self.weaviate_client.schema.create_class(schema)
        
        # 批量导入
        with self.weaviate_client.batch as batch:
            batch.batch_size = 100
            
            for chunk in chunks:
                properties = {
                    "chunk_id": chunk.chunk_id,
                    "content": chunk.content,
                    "doc_id": chunk.doc_id,
                    "doc_name": chunk.doc_name,
                    "doc_type": chunk.doc_type,
                    "section": chunk.section,
                    "chunk_index": chunk.chunk_index,
                    "total_chunks": chunk.total_chunks,
                    "department": chunk.metadata.get("department", ""),
                    "metadata": json.dumps(chunk.metadata)
                }
                
                batch.add_data_object(
                    data_object=properties,
                    class_name=class_name,
                    vector=chunk.embedding
                )
        
        logger.info("保存完成")
    
    def process_batch(
        self,
        input_dir: str,
        output_dir: str = "./processed"
    ):
        """批量处理文档"""
        
        Path(output_dir).mkdir(exist_ok=True)
        
        all_chunks = []
        
        # 支持的文件类型
        extensions = ['.pdf', '.docx', '.txt', '.md', '.xlsx']
        
        for ext in extensions:
            files = list(Path(input_dir).glob(f"**/*{ext}"))
            
            for file_path in files:
                try:
                    # 从路径推断文档类型和部门
                    parts = file_path.parts
                    department = parts[-2] if len(parts) > 1 else ""
                    doc_type = parts[-3] if len(parts) > 2 else ""
                    
                    chunks = self.process_document(
                        str(file_path),
                        doc_type=doc_type,
                        department=department
                    )
                    
                    all_chunks.extend(chunks)
                    
                except Exception as e:
                    logger.error(f"处理失败 {file_path}: {str(e)}")
        
        # 生成向量
        all_chunks = self.generate_embeddings(all_chunks)
        
        # 保存到数据库
        self.save_to_weaviate(all_chunks)
        
        # 导出JSON备份
        output_file = Path(output_dir) / "chunks.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump([{
                "chunk_id": c.chunk_id,
                "content": c.content,
                "doc_name": c.doc_name,
                "section": c.section,
                "metadata": c.metadata
            } for c in all_chunks], f, ensure_ascii=False, indent=2)
        
        logger.info(f"批量处理完成，共 {len(all_chunks)} 块，已保存到 {output_file}")
        
        return all_chunks


# 使用示例
if __name__ == "__main__":
    # 初始化处理器
    processor = DocumentProcessor(
        embedding_model="BAAI/bge-large-zh",
        chunk_size=500,
        chunk_overlap=100
    )
    
    # 处理单个文档
    chunks = processor.process_document(
        "./docs/维修SOP_v2.1.pdf",
        doc_type="维修SOP",
        department="运营部",
        version="2.1"
    )
    
    # 生成向量并保存
    chunks = processor.generate_embeddings(chunks)
    processor.save_to_weaviate(chunks)
    
    # 或批量处理
    # processor.process_batch("./docs/raw", "./docs/processed")
