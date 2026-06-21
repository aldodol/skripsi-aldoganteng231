from locust import HttpUser, task, between
from common.utils import generate_customer_name, generate_order_id
import random

class ChoreographyFailureUser(HttpUser):
    host = "http://localhost:8002"
    wait_time = between(1, 3)

    @task(1)
    def test_payment_fail(self):
        # Test choreography with injected payment failure.
        order_data = {
            "order_id": generate_order_id(),
            "customer_name": generate_customer_name(),
            "product_id": "PRD-001",
            "qty": random.randint(1, 5),
            "amount": round(random.uniform(10.0, 100.0), 2),
            "fail_mode": "PAYMENT_FAIL",
        }
        with self.client.post("/choreograph", json=order_data, catch_response=True) as response:
            if response.status_code == 200:
                response.success()  # Failure handled by saga compensation
            else:
                response.failure(f"Payment fail test failed: {response.status_code} - {response.text}")

    @task(1)
    def test_inventory_fail(self):
        # Test choreography with injected inventory failure.
        order_data = {
            "order_id": generate_order_id(),
            "customer_name": generate_customer_name(),
            "product_id": "PRD-001",
            "qty": random.randint(1, 5),
            "amount": round(random.uniform(10.0, 100.0), 2),
            "fail_mode": "INVENTORY_FAIL",
        }
        with self.client.post("/choreograph", json=order_data, catch_response=True) as response:
            if response.status_code == 200:
                response.success()  # Failure handled
            else:
                response.failure(f"Inventory fail test failed: {response.status_code} - {response.text}")

