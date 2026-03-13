"""
库存查询工具
包含：数据库查询、权限校验、结果格式化
"""

import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
from contextlib import contextmanager
from typing import List, Dict, Any, Optional
import logging
from dataclasses import dataclass
from functools import lru_cache

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class InventoryItem:
    """库存项数据类"""
    store_id: str
    store_name: str
    city: str
    product_id: str
    product_name: str
    category: str
    current_stock: int
    reorder_threshold: int
    last_updated: str
    
    @property
    def stock_status(self) -> str:
        """库存状态"""
        if self.current_stock == 0:
            return "缺货"
        elif self.current_stock <= self.reorder_threshold:
            return "库存紧张"
        else:
            return "充足"
    
    @property
    def status_emoji(self) -> str:
        """状态表情"""
        status_map = {
            "缺货": "🔴",
            "库存紧张": "🟡",
            "充足": "🟢"
        }
        return status_map.get(self.stock_status, "⚪")


class InventoryQueryClient:
    """库存查询客户端"""
    
    def __init__(
        self,
        db_config: Dict[str, str],
        min_connections: int = 1,
        max_connections: int = 10
    ):
        """
        初始化库存查询客户端
        
        Args:
            db_config: 数据库配置
                - host: 数据库主机
                - port: 端口
                - database: 数据库名
                - user: 用户名
                - password: 密码
            min_connections: 最小连接数
            max_connections: 最大连接数
        """
        self.db_config = db_config
        
        # 创建连接池
        try:
            self.pool = ThreadedConnectionPool(
                minconn=min_connections,
                maxconn=max_connections,
                **db_config
            )
            logger.info(f"数据库连接池创建成功: {db_config.get('host')}")
        except Exception as e:
            logger.error(f"连接池创建失败: {str(e)}")
            raise
    
    @contextmanager
    def get_connection(self):
        """获取数据库连接（上下文管理器）"""
        conn = None
        try:
            conn = self.pool.getconn()
            yield conn
        finally:
            if conn:
                self.pool.putconn(conn)
    
    def check_user_permission(self, user_id: str, city: Optional[str] = None) -> Dict[str, Any]:
        """
        检查用户权限
        
        Returns:
            {
                "allowed": bool,
                "allowed_cities": List[str],
                "error": str (如果无权限)
            }
        """
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # 查询用户权限
                cur.execute("""
                    SELECT cities, role 
                    FROM user_permissions 
                    WHERE user_id = %s AND status = 'active'
                """, (user_id,))
                
                result = cur.fetchone()
                
                if not result:
                    return {
                        "allowed": False,
                        "allowed_cities": [],
                        "error": "用户无权限或账号未激活"
                    }
                
                allowed_cities = result.get('cities', [])
                role = result.get('role', '')
                
                # 管理员拥有所有权限
                if role == 'admin':
                    return {
                        "allowed": True,
                        "allowed_cities": ['*'],  # * 表示所有城市
                        "role": role
                    }
                
                # 检查特定城市权限
                if city and city not in allowed_cities:
                    return {
                        "allowed": False,
                        "allowed_cities": allowed_cities,
                        "error": f"您无权查询{city}的库存，可查询城市: {', '.join(allowed_cities)}"
                    }
                
                return {
                    "allowed": True,
                    "allowed_cities": allowed_cities,
                    "role": role
                }
    
    def query_inventory(
        self,
        city: Optional[str] = None,
        product: Optional[str] = None,
        store_id: Optional[str] = None,
        category: Optional[str] = None,
        min_stock: Optional[int] = None,
        max_stock: Optional[int] = None,
        limit: int = 100,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        查询库存
        
        Args:
            city: 城市名称
            product: 商品名称或ID
            store_id: 门店ID
            category: 商品类别
            min_stock: 最小库存（用于低库存预警）
            max_stock: 最大库存
            limit: 返回条数限制
            user_id: 用户ID（用于权限校验）
        
        Returns:
            {
                "success": bool,
                "data": List[InventoryItem],
                "total": int,
                "summary": Dict
            }
        """
        
        # 权限校验
        if user_id:
            permission = self.check_user_permission(user_id, city)
            if not permission["allowed"]:
                return {
                    "success": False,
                    "error": permission["error"],
                    "data": [],
                    "total": 0
                }
        
        # 构建查询
        query = """
            SELECT 
                s.store_id,
                s.store_name,
                s.city,
                p.product_id,
                p.product_name,
                p.category,
                i.current_stock,
                i.reorder_threshold,
                i.last_updated::text as last_updated
            FROM inventory i
            JOIN stores s ON i.store_id = s.store_id
            JOIN products p ON i.product_id = p.product_id
            WHERE 1=1
        """
        
        params = []
        
        if city:
            query += " AND s.city = %s"
            params.append(city)
        
        if product:
            query += " AND (p.product_name ILIKE %s OR p.product_id = %s)"
            params.extend([f"%{product}%", product])
        
        if store_id:
            query += " AND s.store_id = %s"
            params.append(store_id)
        
        if category:
            query += " AND p.category = %s"
            params.append(category)
        
        if min_stock is not None:
            query += " AND i.current_stock <= %s"
            params.append(min_stock)
        
        if max_stock is not None:
            query += " AND i.current_stock >= %s"
            params.append(max_stock)
        
        # 排序和限制
        query += " ORDER BY i.current_stock ASC, s.city, p.product_name"
        query += " LIMIT %s"
        params.append(limit)
        
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                
                # 转换为数据类
                items = [InventoryItem(**dict(row)) for row in rows]
                
                # 计算汇总
                summary = self._calculate_summary(items)
                
                return {
                    "success": True,
                    "data": [self._item_to_dict(item) for item in items],
                    "total": len(items),
                    "summary": summary
                }
    
    def _item_to_dict(self, item: InventoryItem) -> Dict[str, Any]:
        """库存项转字典"""
        return {
            "store_id": item.store_id,
            "store_name": item.store_name,
            "city": item.city,
            "product_id": item.product_id,
            "product_name": item.product_name,
            "category": item.category,
            "current_stock": item.current_stock,
            "reorder_threshold": item.reorder_threshold,
            "stock_status": item.stock_status,
            "status_emoji": item.status_emoji,
            "last_updated": item.last_updated
        }
    
    def _calculate_summary(self, items: List[InventoryItem]) -> Dict[str, Any]:
        """计算汇总信息"""
        if not items:
            return {
                "total_stores": 0,
                "total_stock": 0,
                "low_stock_count": 0,
                "out_of_stock_count": 0
            }
        
        stores = set(item.store_id for item in items)
        total_stock = sum(item.current_stock for item in items)
        low_stock = sum(1 for item in items if item.stock_status == "库存紧张")
        out_of_stock = sum(1 for item in items if item.stock_status == "缺货")
        
        return {
            "total_stores": len(stores),
            "total_stock": total_stock,
            "low_stock_count": low_stock,
            "out_of_stock_count": out_of_stock
        }
    
    def get_low_stock_alert(self, threshold: int = 10, user_id: Optional[str] = None) -> Dict[str, Any]:
        """获取低库存预警"""
        return self.query_inventory(min_stock=threshold, user_id=user_id)
    
    def get_store_list(self, city: Optional[str] = None) -> List[Dict[str, str]]:
        """获取门店列表"""
        query = "SELECT store_id, store_name, city FROM stores WHERE 1=1"
        params = []
        
        if city:
            query += " AND city = %s"
            params.append(city)
        
        query += " ORDER BY city, store_name"
        
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params)
                return [dict(row) for row in cur.fetchall()]
    
    def get_product_list(self, category: Optional[str] = None) -> List[Dict[str, str]]:
        """获取商品列表"""
        query = "SELECT product_id, product_name, category FROM products WHERE 1=1"
        params = []
        
        if category:
            query += " AND category = %s"
            params.append(category)
        
        query += " ORDER BY category, product_name"
        
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params)
                return [dict(row) for row in cur.fetchall()]
    
    def format_as_markdown(self, result: Dict[str, Any]) -> str:
        """格式化为Markdown表格"""
        if not result.get("success"):
            return f"❌ 查询失败: {result.get('error', '未知错误')}"
        
        items = result.get("data", [])
        summary = result.get("summary", {})
        
        if not items:
            return "未找到相关库存信息"
        
        lines = [
            "| 门店 | 商品 | 库存 | 状态 |",
            "|------|------|------|------|"
        ]
        
        for item in items:
            lines.append(
                f"| {item['store_name']} | {item['product_name']} | "
                f"{item['current_stock']} | {item['status_emoji']} {item['stock_status']} |"
            )
        
        # 添加汇总
        lines.append(f"\n**汇总**: {summary['total_stores']}家门店，总库存{summary['total_stock']}件")
        
        if summary['low_stock_count'] > 0:
            lines.append(f"⚠️ 其中{summary['low_stock_count']}项库存紧张，建议补货")
        
        return "\n".join(lines)
    
    def close(self):
        """关闭连接池"""
        if self.pool:
            self.pool.closeall()
            logger.info("数据库连接池已关闭")


# SQL表结构定义
SCHEMA_SQL = """
-- 门店表
CREATE TABLE IF NOT EXISTS stores (
    store_id VARCHAR(20) PRIMARY KEY,
    store_name VARCHAR(100) NOT NULL,
    city VARCHAR(50) NOT NULL,
    address TEXT,
    manager_name VARCHAR(50),
    phone VARCHAR(20),
    created_at TIMESTAMP DEFAULT NOW(),
    status VARCHAR(20) DEFAULT 'active'
);

-- 商品表
CREATE TABLE IF NOT EXISTS products (
    product_id VARCHAR(20) PRIMARY KEY,
    product_name VARCHAR(100) NOT NULL,
    category VARCHAR(50),
    unit_price DECIMAL(10,2),
    supplier_id VARCHAR(20),
    status VARCHAR(20) DEFAULT 'active'
);

-- 库存表
CREATE TABLE IF NOT EXISTS inventory (
    store_id VARCHAR(20) REFERENCES stores(store_id),
    product_id VARCHAR(20) REFERENCES products(product_id),
    current_stock INTEGER DEFAULT 0,
    reorder_threshold INTEGER DEFAULT 10,
    last_updated TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (store_id, product_id)
);

-- 用户权限表
CREATE TABLE IF NOT EXISTS user_permissions (
    user_id VARCHAR(50) PRIMARY KEY,
    role VARCHAR(20) DEFAULT 'operator',
    cities TEXT[],  -- 可访问的城市列表
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_inventory_stock ON inventory(current_stock);
CREATE INDEX IF NOT EXISTS idx_inventory_store ON inventory(store_id);
CREATE INDEX IF NOT EXISTS idx_stores_city ON stores(city);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
"""


# Dify工具定义
INVENTORY_TOOL_DEFINITION = {
    "name": "query_inventory",
    "description": "查询商品库存，支持按城市、门店、商品筛选",
    "parameters": {
        "type": "object",
        "properties": {
            "city": {
                "type": "string",
                "description": "城市名称，如深圳、北京"
            },
            "product": {
                "type": "string",
                "description": "商品名称或ID"
            },
            "store_id": {
                "type": "string",
                "description": "门店ID"
            },
            "category": {
                "type": "string",
                "description": "商品类别"
            }
        }
    }
}


# 使用示例
if __name__ == "__main__":
    # 数据库配置
    db_config = {
        "host": "localhost",
        "port": "5432",
        "database": "retail_db",
        "user": "postgres",
        "password": "your_password"
    }
    
    # 初始化客户端
    client = InventoryQueryClient(db_config)
    
    try:
        # 查询深圳可乐库存
        result = client.query_inventory(
            city="深圳",
            product="可乐",
            user_id="user_001"
        )
        
        # 打印Markdown格式
        print(client.format_as_markdown(result))
        
        # 获取低库存预警
        alert = client.get_low_stock_alert(threshold=10)
        print(f"\n低库存预警: {alert['summary']['low_stock_count']}项")
        
    finally:
        client.close()
