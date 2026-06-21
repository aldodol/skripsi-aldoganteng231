from locust import HttpUser, task, between
from common.utils import generate_customer_name, generate_order_id
import random

class OrchestrationNormalUser(HttpUser):
    host = "http://localhost:8001"
    wait_time = between(1, 3)

    @task
    def normal_orchestrate_order(self):
        """Normal orchestration saga test."""
        order_data = {
            "order_id": generate_order_id(),
            "customer_name": generate_customer_name(),
            "product_id": "PRD-001",
            "qty": random.randint(1, 5),
            "amount": round(random.uniform(10.0, 100.0), 2)
        }
        with self.client.post(
            "/orchestrate",
            json=order_data,
            catch_response=True
        ) as response:
            if response.status_code == 200 and response.json().get("success"):
                response.success()
            else:
                response.failure(f"Normal orchestration failed: {response.status_code} - {response.text}")

