from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from nameko.standalone.rpc import ClusterRpcProxy
import logging
import time

logger = logging.getLogger("gateway")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s:%(name)s:%(message)s"))
    logger.addHandler(_h)

app = FastAPI(title="Saga Orchestration Gateway - Dockerized")

class OrderRequest(BaseModel):
    order_id: str
    customer_name: str  
    product_id: str
    qty: int
    amount: float
    fail_mode: str | None = None

CONFIG = {
    'AMQP_URI': 'amqp://admin:admin@rabbitmq:5672/saga_app'
}
RPC_TIMEOUT = 35
POLL_INTERVAL_SECONDS = 0.2
POLL_TIMEOUT_SECONDS = 30

@app.post("/orchestrate")
async def orchestrate(request: OrderRequest):
    try:
        t0 = time.time()

        payload = request.dict()
        rpc_payload = {
            "order_id": payload["order_id"],
            "customer_name": payload["customer_name"],
            "product_id": payload["product_id"],
            "qty": payload["qty"],
            "amount": payload["amount"],
            "fail_mode": payload.get("fail_mode"),
        }

        order_id = rpc_payload["order_id"]
        fail_mode = rpc_payload.get("fail_mode")

        logger.info(
            "[gateway][%s] t=%ss STEP orchestrate request start qty=%s amount=%s fail_mode=%s",
            order_id,
            t0,
            rpc_payload.get("qty"),
            rpc_payload.get("amount"),
            fail_mode,
        )

        with ClusterRpcProxy(CONFIG, timeout=RPC_TIMEOUT) as proxy:
            result = proxy.orchestration_service.create_order_saga(**rpc_payload)
            logger.info(
                "[gateway][%s] t=%ss STEP create_order_saga rpc_return=%s",
                order_id,
                time.time(),
                result,
            )

            start = time.time()
            tries = 0
            while True:
                tries += 1
                order_result = proxy.order_service.get_order_result(order_id)

                if tries % 10 == 0 and not order_result.get("ready"):
                    status = (order_result.get("order") or {}).get("status")
                    logger.info(
                        "[gateway][%s] t=%ss POLL tries=%s status=%s",
                        order_id,
                        time.time(),
                        tries,
                        status,
                    )

                if order_result.get("ready"):
                    return {
                        "success": order_result["success"],
                        "order": order_result.get("order"),
                    }

                if time.time() - start >= POLL_TIMEOUT_SECONDS:
                    return {
                        "success": False,
                        "order": order_result.get("order"),
                    }

                time.sleep(POLL_INTERVAL_SECONDS)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Orchestrate failed: {str(e)}")



@app.get("/")
async def root():
    return {
        "ready": True,
        "message": "Saga Orchestration Gateway Ready! POST /orchestrate",
        "docs": "/docs"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
