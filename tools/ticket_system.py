"""
工单系统API封装
包含：创建工单、查询状态、重试机制、熔断降级
"""

import requests
import time
import logging
from typing import Optional, Dict, Any, Callable
from functools import wraps
from dataclasses import dataclass
from enum import Enum

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """熔断器状态"""
    CLOSED = "closed"      # 正常
    OPEN = "open"          # 熔断
    HALF_OPEN = "half_open"  # 半开


@dataclass
class CircuitBreaker:
    """熔断器"""
    failure_threshold: int = 5
    recovery_timeout: int = 30
    half_open_max_calls: int = 3
    
    def __post_init__(self):
        self.failure_count = 0
        self.last_failure_time = None
        self.state = CircuitState.CLOSED
        self.half_open_calls = 0
    
    def call(self, func: Callable, *args, **kwargs):
        """执行带熔断保护的调用"""
        
        if self.state == CircuitState.OPEN:
            if time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.half_open_calls = 0
                logger.info("熔断器进入半开状态")
            else:
                raise Exception("服务熔断中，请稍后重试")
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise e
    
    def _on_success(self):
        """成功回调"""
        if self.state == CircuitState.HALF_OPEN:
            self.half_open_calls += 1
            if self.half_open_calls >= self.half_open_max_calls:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                logger.info("熔断器关闭，服务恢复")
        else:
            self.failure_count = 0
    
    def _on_failure(self):
        """失败回调"""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            logger.warning("半开状态失败，熔断器打开")
        elif self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.warning(f"失败次数达{self.failure_threshold}，熔断器打开")


def retry_with_backoff(max_attempts: int = 3, backoff_factor: float = 2.0):
    """指数退避重试装饰器"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except requests.exceptions.Timeout:
                    if attempt == max_attempts - 1:
                        logger.error(f"{func.__name__} 超时，重试{max_attempts}次后失败")
                        raise
                    wait_time = backoff_factor ** attempt
                    logger.warning(f"{func.__name__} 超时，{wait_time}秒后重试...")
                    time.sleep(wait_time)
                except requests.exceptions.HTTPError as e:
                    # 4xx错误不重试
                    if e.response.status_code < 500:
                        raise
                    if attempt == max_attempts - 1:
                        logger.error(f"{func.__name__} 服务器错误，重试失败")
                        raise
                    wait_time = backoff_factor ** attempt
                    logger.warning(f"{func.__name__} 服务器错误，{wait_time}秒后重试...")
                    time.sleep(wait_time)
            return None
        return wrapper
    return decorator


class TicketSystemClient:
    """工单系统客户端"""
    
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.company.com",
        timeout: int = 5,
        enable_circuit_breaker: bool = True
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        
        # 初始化session
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        })
        
        # 熔断器
        self.circuit_breaker = CircuitBreaker() if enable_circuit_breaker else None
        
        logger.info(f"TicketSystemClient 初始化完成，base_url: {base_url}")
    
    def _make_request(self, method: str, endpoint: str, **kwargs) -> Dict[str, Any]:
        """发送HTTP请求"""
        url = f"{self.base_url}{endpoint}"
        
        try:
            response = self.session.request(
                method=method,
                url=url,
                timeout=self.timeout,
                **kwargs
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout:
            logger.error(f"请求超时: {url}")
            raise
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP错误 {e.response.status_code}: {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"请求异常: {str(e)}")
            raise
    
    @retry_with_backoff(max_attempts=3)
    def create_ticket(
        self,
        device_id: str,
        fault_type: str,
        description: str,
        urgency: str = "normal",
        reporter_id: Optional[str] = None,
        attachments: Optional[list] = None,
        location: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        创建工单
        
        Args:
            device_id: 设备ID，如A123
            fault_type: 故障类型
            description: 故障描述
            urgency: 紧急程度 (normal/urgent/critical)
            reporter_id: 报修人ID
            attachments: 附件列表
            location: 设备位置
        
        Returns:
            包含ticket_id、estimated_time等信息的字典
        """
        
        payload = {
            "device_id": device_id,
            "fault_type": fault_type,
            "description": description,
            "urgency": urgency,
            "source": "ai_agent",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")
        }
        
        if reporter_id:
            payload["reporter_id"] = reporter_id
        if attachments:
            payload["attachments"] = attachments
        if location:
            payload["location"] = location
        
        # 使用熔断器保护
        if self.circuit_breaker:
            result = self.circuit_breaker.call(
                self._make_request,
                "POST",
                "/tickets",
                json=payload
            )
        else:
            result = self._make_request("POST", "/tickets", json=payload)
        
        logger.info(f"工单创建成功: {result.get('ticket_id')}")
        
        return {
            "success": True,
            "ticket_id": result["ticket_id"],
            "estimated_time": result.get("estimated_resolution_time", "24小时内"),
            "ticket_url": result.get("ticket_url"),
            "priority": result.get("priority", urgency),
            "status": result.get("status", "open")
        }
    
    @retry_with_backoff(max_attempts=2)
    def get_ticket_status(self, ticket_id: str) -> Dict[str, Any]:
        """查询工单状态"""
        
        result = self._make_request("GET", f"/tickets/{ticket_id}")
        
        return {
            "ticket_id": ticket_id,
            "status": result["status"],  # open, in_progress, resolved, closed
            "priority": result.get("priority"),
            "assignee": result.get("assignee_name"),
            "assignee_phone": result.get("assignee_phone"),
            "created_at": result["created_at"],
            "updated_at": result["updated_at"],
            "resolution_notes": result.get("resolution_notes"),
            "estimated_resolution": result.get("estimated_resolution_time")
        }
    
    def update_ticket(
        self,
        ticket_id: str,
        status: Optional[str] = None,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """更新工单"""
        
        payload = {}
        if status:
            payload["status"] = status
        if notes:
            payload["notes"] = notes
        
        result = self._make_request(
            "PATCH",
            f"/tickets/{ticket_id}",
            json=payload
        )
        
        return {"success": True, "ticket_id": ticket_id, "updated": result}
    
    def list_tickets(
        self,
        device_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 10
    ) -> list:
        """查询工单列表"""
        
        params = {"limit": limit}
        if device_id:
            params["device_id"] = device_id
        if status:
            params["status"] = status
        
        result = self._make_request("GET", "/tickets", params=params)
        return result.get("tickets", [])
    
    def health_check(self) -> bool:
        """健康检查"""
        try:
            response = self.session.get(
                f"{self.base_url}/health",
                timeout=2
            )
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"健康检查失败: {str(e)}")
            return False
    
    def get_statistics(self, days: int = 7) -> Dict[str, Any]:
        """获取工单统计"""
        
        result = self._make_request(
            "GET",
            "/tickets/statistics",
            params={"days": days}
        )
        
        return {
            "total_tickets": result.get("total", 0),
            "resolved": result.get("resolved", 0),
            "avg_resolution_time": result.get("avg_resolution_time_hours"),
            "by_priority": result.get("by_priority", {}),
            "by_fault_type": result.get("by_fault_type", {})
        }


# Dify工具定义
TICKET_TOOL_DEFINITION = {
    "name": "create_ticket",
    "description": "创建设备故障工单，用于报修设备问题",
    "parameters": {
        "type": "object",
        "properties": {
            "device_id": {
                "type": "string",
                "description": "设备ID，如A123、B456"
            },
            "fault_type": {
                "type": "string",
                "enum": ["无法出货", "屏幕故障", "支付失败", "网络中断", "卡货", "其他"],
                "description": "故障类型"
            },
            "description": {
                "type": "string",
                "description": "故障详细描述"
            },
            "urgency": {
                "type": "string",
                "enum": ["normal", "urgent", "critical"],
                "description": "紧急程度：normal-普通(24h), urgent-紧急(2h), critical-特急(立即)"
            }
        },
        "required": ["device_id", "fault_type", "description"]
    }
}


# 使用示例
if __name__ == "__main__":
    # 初始化客户端
    client = TicketSystemClient(
        api_key="your_api_key_here",
        base_url="https://api.company.com"
    )
    
    # 健康检查
    if client.health_check():
        print("✅ 工单系统正常")
    else:
        print("❌ 工单系统异常")
    
    # 创建工单
    try:
        result = client.create_ticket(
            device_id="A123",
            fault_type="屏幕故障",
            description="屏幕黑屏，无法显示商品信息",
            urgency="urgent",
            reporter_id="user_001"
        )
        print(f"✅ 工单创建成功: {result['ticket_id']}")
    except Exception as e:
        print(f"❌ 工单创建失败: {str(e)}")
    
    # 查询工单状态
    try:
        status = client.get_ticket_status("20240313001")
        print(f"工单状态: {status['status']}")
    except Exception as e:
        print(f"查询失败: {str(e)}")
