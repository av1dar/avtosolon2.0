"""Автотести API. Запуск: pip install pytest httpx  ->  python -m pytest tests -v"""
import os, sys, tempfile, time
os.environ["AUTOSALON_DB"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from fastapi.testclient import TestClient
import main

CAR = {"brand": "Skoda", "model": "Superb", "year": 2020, "mileage": 50000, "engine": "2.0 бензин", "fuel": "Бензин",
       "transmission": "Автомат", "price": 25000, "status": "available", "vin": "TMBJJ7NP5L7123407"}


@pytest.fixture(scope="module")
def c():
    with TestClient(main.app) as cl:
        yield cl


def tok(c, u, p):
    r = c.post("/api/login", json={"username": u, "password": p}); assert r.status_code == 200; return {"Authorization": r.json()["token"]}


@pytest.fixture(scope="module")
def H(c):
    return {k: tok(c, u, p) for k, (u, p) in {"admin": ("admin", "admin123"), "mgr": ("manager1", "manager123"), "buh": ("buh", "buh12345"), "boss": ("boss", "boss12345")}.items()}


def test_FR01_login_and_hash(c):
    assert c.post("/api/login", json={"username": "admin", "password": "bad"}).status_code == 401
    assert c.get("/api/cars").status_code == 401
    with main.Session() as s:
        h = s.query(main.User).filter_by(username="admin").first().pw
    assert "admin123" not in h and h.count("$") == 1 and len(h.split("$")[1]) == 64


def test_FR02_roles(c, H):
    assert c.post("/api/cars", headers=H["buh"], json=CAR).status_code == 403
    assert c.get("/api/clients", headers=H["buh"]).status_code == 403
    assert c.get("/api/users", headers=H["mgr"]).status_code == 403
    assert c.get("/api/testdrives", headers=H["buh"]).status_code == 403
    assert c.get("/api/reports/sales.csv", headers=H["mgr"]).status_code == 403
    assert c.get("/api/users", headers=H["admin"]).status_code == 200


def test_FR03_FR04_cars_crud_and_search(c, H):
    r = c.post("/api/cars", headers=H["mgr"], json=CAR); assert r.status_code == 201; i = r.json()["id"]
    assert c.put(f"/api/cars/{i}", headers=H["mgr"], json=CAR | {"price": 26000}).json()["price"] == 26000
    assert c.patch(f"/api/cars/{i}/status", headers=H["mgr"], json={"status": "reserved"}).json()["status"] == "reserved"
    assert [x["model"] for x in c.get("/api/cars?q=superb", headers=H["mgr"]).json()] == ["Superb"]
    assert c.get("/api/cars?q=TMBJJ7", headers=H["mgr"]).json()[0]["id"] == i
    assert all(x["price"] <= 20000 for x in c.get("/api/cars?price_max=20000", headers=H["mgr"]).json())
    assert all(x["year"] == 2019 for x in c.get("/api/cars?year=2019", headers=H["mgr"]).json())
    assert c.post("/api/cars", headers=H["mgr"], json=CAR).status_code == 409  # дубль VIN
    assert c.delete(f"/api/cars/{i}", headers=H["mgr"]).status_code == 204
    assert c.get(f"/api/cars/{i}", headers=H["mgr"]).status_code == 404


def test_FR05_clients(c, H):
    r = c.post("/api/clients", headers=H["mgr"], json={"full_name": "Тест Клієнт", "phone": "+380509999999", "email": "t@example.com"}); assert r.status_code == 201
    i = r.json()["id"]
    assert c.put(f"/api/clients/{i}", headers=H["mgr"], json={"full_name": "Тест Клієнтович", "phone": "+380509999999", "email": ""}).status_code == 200
    assert c.delete("/api/clients/1", headers=H["mgr"]).status_code == 409  # є продажі
    assert c.delete(f"/api/clients/{i}", headers=H["mgr"]).status_code == 204


def test_FR06_sale(c, H):
    car = next(x for x in c.get("/api/cars?status=available", headers=H["mgr"]).json())
    sale = {"car_id": car["id"], "client_id": 2, "date": "2026-11-10", "price": 20000, "payment": "Картка"}
    r = c.post("/api/sales", headers=H["mgr"], json=sale); assert r.status_code == 201 and r.json()["manager_id"] == 2
    assert c.get(f"/api/cars/{car['id']}", headers=H["mgr"]).json()["status"] == "sold"
    assert c.post("/api/sales", headers=H["mgr"], json=sale).status_code == 409  # повторний продаж
    assert c.post("/api/sales", headers=H["buh"], json=sale).status_code == 403
    assert c.delete(f"/api/sales/{r.json()['id']}", headers=H["mgr"]).status_code == 403
    assert c.delete(f"/api/sales/{r.json()['id']}", headers=H["admin"]).status_code == 204
    assert c.get(f"/api/cars/{car['id']}", headers=H["mgr"]).json()["status"] == "available"


def test_FR07_testdrive_conflicts(c, H):
    t = next(x for x in c.get("/api/testdrives", headers=H["mgr"]).json() if x["manager_id"] == 2 and x["status"] != "Скасовано")  # запис manager1
    base = {"car_id": t["car_id"], "client_id": 9, "start": t["start"], "duration": 30, "status": "Заплановано"}
    assert c.post("/api/testdrives", headers=H["mgr"], json=base).status_code == 409  # той самий автомобіль
    other = next(x for x in c.get("/api/cars?status=available", headers=H["mgr"]).json() if x["id"] != t["car_id"])
    assert c.post("/api/testdrives", headers=H["mgr"], json=base | {"car_id": other["id"]}).status_code == 409  # той самий менеджер
    ok = c.post("/api/testdrives", headers=H["mgr"], json=base | {"car_id": other["id"], "start": "2030-01-01T09:00"}); assert ok.status_code == 201
    assert c.post("/api/testdrives", headers=H["mgr"], json=base | {"car_id": other["id"], "start": "2030-01-01T09:00", "status": "Скасовано"}).status_code == 201


def test_FR08_stats_and_csv(c, H):
    st = c.get("/api/stats", headers=H["boss"]).json()
    rows = c.get("/api/sales", headers=H["boss"]).json()
    assert st["sales"] == len(rows) == 8 and st["total"] == sum(r["price"] for r in rows) and round(st["avg"], 2) == round(st["total"] / 8, 2)
    assert len(st["by_month"]) >= 1 and sum(m["count"] for m in st["by_manager"]) == 8
    assert c.get("/api/stats?date_from=2099-01-01", headers=H["boss"]).json()["sales"] == 0
    r = c.get("/api/reports/sales.csv", headers=H["buh"]); assert r.status_code == 200 and len(r.text.strip().splitlines()) == 9


def test_FR09_users_and_registration(c, H):
    assert c.post("/api/register", json={"username": "newuser", "full_name": "Новий Працівник", "password": "secret1"}).status_code == 201
    assert c.post("/api/login", json={"username": "newuser", "password": "secret1"}).status_code == 403  # очікує підтвердження
    u = next(x for x in c.get("/api/users", headers=H["admin"]).json() if x["username"] == "newuser")
    assert c.put(f"/api/users/{u['id']}", headers=H["admin"], json={"username": "newuser", "full_name": u["full_name"], "role": "manager", "active": True}).status_code == 200
    assert c.post("/api/login", json={"username": "newuser", "password": "secret1"}).status_code == 200
    assert c.put("/api/users/1", headers=H["admin"], json={"username": "admin", "full_name": "Олена Адміненко", "role": "admin", "active": False}).status_code == 400
    assert c.post("/api/me/password", headers=H["buh"], json={"old": "wrong", "new": "newpass1"}).status_code == 400


def test_FR10_validation(c, H):
    assert c.post("/api/clients", headers=H["mgr"], json={"full_name": "ab", "phone": "1"}).status_code == 422
    assert c.post("/api/cars", headers=H["mgr"], json=CAR | {"vin": "123"}).status_code == 422
    assert c.post("/api/cars", headers=H["mgr"], json=CAR | {"price": -5, "vin": "TMBJJ7NP5L7123408"}).status_code == 422


def test_NFR_response_time_2000_cars(c, H):
    with main.Session() as s:
        s.add_all([main.Car(brand="Perf", model=f"M{i}", year=2015 + i % 10, mileage=i, engine="1.6", fuel="Бензин", transmission="Механіка",
                            price=10000 + i, status="available", vin=f"PERF{i:013d}") for i in range(2000)]); s.commit()
    t = []
    for q in ("m19", "PERF000000000150", "audi"):
        a = time.perf_counter(); r = c.get(f"/api/cars?q={q}", headers=H["mgr"]); t.append(time.perf_counter() - a); assert r.status_code == 200
    a = time.perf_counter(); c.get("/api/stats", headers=H["boss"]); t.append(time.perf_counter() - a)
    print(f"\nmax response time on ~2000 cars: {max(t):.3f} s")
    assert max(t) < 2.0
