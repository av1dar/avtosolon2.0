import csv, hashlib, hmac, io, os, secrets
from datetime import date, datetime, timedelta
from typing import Literal, Optional
from fastapi import Depends, Header
from fastapi.responses import Response
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Text, create_engine, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import declarative_base, sessionmaker

engine = create_engine(os.environ.get("AUTOSALON_DB", "sqlite:///autosalon.db"), connect_args={"check_same_thread": False})


@__import__("sqlalchemy").event.listens_for(engine, "connect")
def _fk(conn, _):  # SQLite: вмикаємо перевірку зовнішніх ключів
    conn.execute("PRAGMA foreign_keys=ON")
Session = sessionmaker(bind=engine)
Base = declarative_base()
Status = Literal["available", "reserved", "sold"]  # У наявності / Зарезервований / Проданий


class Car(Base):
    __tablename__ = "cars"
    id = Column(Integer, primary_key=True)
    brand = Column(String(40), nullable=False, index=True)
    model = Column(String(60), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    mileage = Column(Integer, nullable=False, default=0)
    engine = Column(String(40), nullable=False)
    fuel = Column(String(20), nullable=False)
    transmission = Column(String(20), nullable=False)
    price = Column(Float, nullable=False)
    status = Column(String(12), nullable=False, default="available", index=True)
    vin = Column(String(17), unique=True, nullable=False)
    description = Column(Text, default="")
    photo = Column(Text, default="")  # URL або data-URL


class CarIn(BaseModel):
    brand: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=60)
    year: int = Field(ge=1990, le=2030)
    mileage: int = Field(ge=0, le=2_000_000)
    engine: str = Field(min_length=1, max_length=40)
    fuel: str
    transmission: str
    price: float = Field(gt=0)
    status: Status = "available"
    vin: str = Field(min_length=17, max_length=17)
    description: str = ""
    photo: str = ""


def dump(c):
    return {k: getattr(c, k) for k in CarIn.model_fields} | {"id": c.id}


app = FastAPI(title="AutoSalon")
TOK = {}  # token -> користувач (у пам'яті)


def user_dep(authorization: str = Header("")):
    u = TOK.get(authorization)
    if not u: raise HTTPException(401, "Потрібна авторизація")
    return u


def need(*roles):
    def dep(u=Depends(user_dep)):
        if u["role"] not in roles: raise HTTPException(403, "Недостатньо прав для цієї дії")
        return u
    return dep


W = Depends(need("admin", "manager"))
ANY = Depends(user_dep)


@app.on_event("startup")
def init():
    Base.metadata.create_all(engine)
    with Session() as s:
        if s.query(Car).count():
            return
        extra = [("Skoda", "Octavia", 2019, 64000, "1.4 бензин", "Бензин", "Механіка", 17900), ("Kia", "Sportage", 2021, 35000, "1.6 дизель", "Дизель", "Автомат", 24500),
                 ("Hyundai", "Tucson", 2020, 48000, "2.0 бензин", "Бензин", "Автомат", 22300), ("Mazda", "CX-5", 2019, 59000, "2.5 бензин", "Бензин", "Автомат", 23100),
                 ("Ford", "Focus", 2018, 83000, "1.5 бензин", "Бензин", "Механіка", 13900), ("Renault", "Megane", 2020, 52000, "1.5 дизель", "Дизель", "Робот", 15800),
                 ("Nissan", "Qashqai", 2021, 30000, "1.3 бензин", "Бензин", "Варіатор", 21700), ("Volvo", "S90", 2019, 71000, "2.0 дизель", "Дизель", "Автомат", 29900),
                 ("Tesla", "Model 3", 2021, 27000, "Електро", "Електро", "Автомат", 34900), ("Opel", "Insignia", 2018, 98000, "2.0 дизель", "Дизель", "Автомат", 14500)]
        for i, (b, m, y, mi, e, f, t, p) in enumerate(extra):
            s.add(Car(brand=b, model=m, year=y, mileage=mi, engine=e, fuel=f, transmission=t, price=p, status="sold" if i < 7 else "available", vin=f"DEMO{i:02d}VIN{y}0{i:04d}"[:17].ljust(17, "0")))
        d = [("BMW", "530i", 2021, 42000, "2.0 бензин", "Бензин", "Автомат", 38500, "available", "WBAJA71000G123401"),
             ("Mercedes-Benz", "E200", 2020, 58000, "2.0 бензин", "Бензин", "Автомат", 36200, "reserved", "WDD2130421A123402"),
             ("Audi", "A6", 2019, 76000, "2.0 дизель", "Дизель", "Автомат", 31900, "available", "WAUZZZ4G9KN123403"),
             ("Toyota", "Camry", 2022, 21000, "2.5 гібрид", "Гібрид", "Автомат", 33800, "available", "4T1B11HK5NU123404"),
             ("Volkswagen", "Passat", 2021, 39000, "2.0 дизель", "Дизель", "Автомат", 27400, "sold", "WVWZZZ3CZMP123405"),
             ("Honda", "Accord", 2018, 91000, "1.5 бензин", "Бензин", "Варіатор", 19800, "available", "1HGCV1F30JA123406")]
        for b, m, y, mi, e, f, t, p, st, v in d:
            s.add(Car(brand=b, model=m, year=y, mileage=mi, engine=e, fuel=f, transmission=t, price=p, status=st, vin=v,
                      photo=f"/static/photos/{b}-{m}.jpg".lower().replace(' ', '-')))
        s.commit()


@app.get("/api/cars", dependencies=[ANY])
def list_cars(q: str = "", brand: str = "", model: str = "", year: Optional[int] = None, fuel: str = "",
              transmission: str = "", price_min: Optional[float] = None, price_max: Optional[float] = None,
              status: str = ""):
    with Session() as s:
        qs = s.query(Car)
        if q:
            like = f"%{q.strip()}%"
            qs = qs.filter(or_(Car.brand.ilike(like), Car.model.ilike(like), Car.vin.ilike(like)))
        for col, val in ((Car.brand, brand), (Car.model, model), (Car.year, year), (Car.fuel, fuel),
                         (Car.transmission, transmission), (Car.status, status)):
            if val not in ("", None):
                qs = qs.filter(col == val)
        if price_min is not None: qs = qs.filter(Car.price >= price_min)
        if price_max is not None: qs = qs.filter(Car.price <= price_max)
        return [dump(c) for c in qs.order_by(Car.id.desc()).all()]


@app.get("/api/cars/{cid}", dependencies=[ANY])
def get_car(cid: int):
    with Session() as s:
        c = s.get(Car, cid)
        if not c: raise HTTPException(404, "Автомобіль не знайдено")
        return dump(c)


def save(s, c, data):
    for k, v in data.model_dump().items(): setattr(c, k, v)
    s.add(c)
    try: s.commit()
    except IntegrityError: s.rollback(); raise HTTPException(409, "Автомобіль із таким VIN уже існує")
    return dump(c)


@app.post("/api/cars", status_code=201, dependencies=[W])
def create(data: CarIn):
    with Session() as s: return save(s, Car(), data)


@app.put("/api/cars/{cid}", dependencies=[W])
def update(cid: int, data: CarIn):
    with Session() as s:
        c = s.get(Car, cid)
        if not c: raise HTTPException(404, "Автомобіль не знайдено")
        return save(s, c, data)


class StatusIn(BaseModel):
    status: Status


@app.patch("/api/cars/{cid}/status", dependencies=[W])
def set_status(cid: int, data: StatusIn):
    with Session() as s:
        c = s.get(Car, cid)
        if not c: raise HTTPException(404, "Автомобіль не знайдено")
        c.status = data.status; s.commit(); return dump(c)


@app.delete("/api/cars/{cid}", status_code=204, dependencies=[W])
def delete(cid: int):
    with Session() as s:
        c = s.get(Car, cid)
        if not c: raise HTTPException(404, "Автомобіль не знайдено")
        if s.query(Sale).filter_by(car_id=cid).first(): raise HTTPException(409, "Автомобіль має пов'язані продажі")
        s.query(TestDrive).filter_by(car_id=cid).delete(); s.delete(c); s.commit()



# ---------------- Користувачі, клієнти, продажі, тест-драйви ----------------
def hp(p, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 100_000).hex()


def chk(p, h): return hmac.compare_digest(hp(p, h.split("$")[0]), h)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(30), unique=True, nullable=False)
    full_name = Column(String(80), nullable=False)
    role = Column(String(12), nullable=False)
    pw = Column(String(200), nullable=False)
    active = Column(Boolean, default=True)


class Client(Base):
    __tablename__ = "clients"
    id = Column(Integer, primary_key=True)
    full_name = Column(String(80), nullable=False, index=True)
    phone = Column(String(20), nullable=False)
    email = Column(String(80), default="")
    created = Column(String(10), default=lambda: date.today().isoformat())
    notes = Column(Text, default="")


class Sale(Base):
    __tablename__ = "sales"
    id = Column(Integer, primary_key=True)
    car_id = Column(Integer, ForeignKey("cars.id"), nullable=False, index=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False, index=True)
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(String(10), nullable=False, index=True)
    price = Column(Float, nullable=False)
    payment = Column(String(30), nullable=False)


class TestDrive(Base):
    __tablename__ = "test_drives"
    id = Column(Integer, primary_key=True)
    car_id = Column(Integer, ForeignKey("cars.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    start = Column(String(16), nullable=False)
    duration = Column(Integer, default=30)
    status = Column(String(14), default="Заплановано")
    notes = Column(Text, default="")


ROLES = Literal["admin", "manager", "accountant", "director"]
TDS = Literal["Заплановано", "Підтверджено", "Завершено", "Скасовано"]


class ClientIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=80)
    phone: str = Field(min_length=7, max_length=20, pattern=r"^[0-9+()\-\s]+$")
    email: str = Field(default="", max_length=80, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")
    notes: str = ""


class SaleIn(BaseModel):
    car_id: int
    client_id: int
    manager_id: Optional[int] = None
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    price: float = Field(gt=0)
    payment: Literal["Готівка", "Картка", "Банківський переказ", "Кредит"]


class TDIn(BaseModel):
    car_id: int
    client_id: int
    manager_id: Optional[int] = None
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    duration: int = Field(ge=15, le=480)
    status: TDS = "Заплановано"
    notes: str = ""


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.]+$")
    full_name: str = Field(min_length=3, max_length=80)
    role: ROLES
    password: Optional[str] = Field(default=None, min_length=6, max_length=64)
    active: bool = True


def d(o, *skip): return {c.name: getattr(o, c.name) for c in o.__table__.columns if c.name not in skip}


def get_or_404(s, M, i, msg="Запис не знайдено"):
    o = s.get(M, i)
    if not o: raise HTTPException(404, msg)
    return o


def commit(s):
    try: s.commit()
    except IntegrityError: s.rollback(); raise HTTPException(409, "Запис порушує обмеження унікальності")


@app.on_event("startup")
def init2():
    with Session() as s:
        for c in s.query(Car).filter((Car.photo == "") | (Car.photo == None)):  # noqa: E711
            f = f"{c.brand}-{c.model}".lower().replace(" ", "-")
            if os.path.exists(f"static/photos/{f}.jpg"): c.photo = f"/static/photos/{f}.jpg"
        s.commit()
        if s.query(User).count(): return
        for u, n, r, p in (("admin", "Олена Адміненко", "admin", "admin123"), ("manager1", "Іван Петренко", "manager", "manager123"),
                           ("manager2", "Олег Іваненко", "manager", "manager123"), ("buh", "Марія Бондар", "accountant", "buh12345"),
                           ("boss", "Сергій Коваль", "director", "boss12345")):
            s.add(User(username=u, full_name=n, role=r, pw=hp(p)))
        for n, p, e in (("Андрій Мельник", "+380501110001", "melnyk@example.com"), ("Софія Шевченко", "+380501110002", "sofia@example.com"), ("Дмитро Коваленко", "+380501110003", ""),
                        ("Ірина Бойко", "+380501110004", "iryna@example.com"), ("Максим Кравчук", "+380501110005", ""), ("Наталія Олійник", "+380501110006", "nata@example.com"),
                        ("Віктор Ткаченко", "+380501110007", ""), ("Юлія Мороз", "+380501110008", "yulia@example.com"), ("Олексій Лисенко", "+380501110009", ""), ("Анна Савченко", "+380501110010", "anna@example.com")):
            s.add(Client(full_name=n, phone=p, email=e, notes="Демонстраційний клієнт"))
        s.commit()
        sold = s.query(Car).filter_by(status="sold").order_by(Car.id).all()
        for i, c in enumerate(sold):
            s.add(Sale(car_id=c.id, client_id=i % 10 + 1, manager_id=2 + i % 2, date=(date.today() - timedelta(days=12 + i * 21)).isoformat(),
                       price=round(c.price * 0.97, -1), payment=("Готівка", "Картка", "Кредит", "Банківський переказ")[i % 4]))
        av = [c.id for c in s.query(Car).filter_by(status="available").all()]
        for i, st in enumerate(("Заплановано", "Підтверджено", "Заплановано", "Завершено")):
            day = date.today() + timedelta(days=(i + 1 if i < 3 else -3))
            s.add(TestDrive(car_id=av[i], client_id=i + 3, manager_id=2 + i % 2, start=f"{day}T1{i}:00", duration=45, status=st))
        s.commit()


@app.post("/api/login")
def login(data: dict):
    with Session() as s:
        u = s.query(User).filter_by(username=str(data.get("username", "")).strip()).first()
        if not u or not chk(str(data.get("password", "")), u.pw): raise HTTPException(401, "Невірний логін або пароль")
        if not u.active: raise HTTPException(403, "Обліковий запис не активовано або заблоковано. Зверніться до адміністратора")
        t = secrets.token_hex(24); me = {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role}
        TOK[t] = me
        return {"token": t, "user": me}


class RegIn(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.]+$")
    full_name: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=6, max_length=64)


@app.post("/api/register", status_code=201)
def register(data: RegIn):
    with Session() as s:
        if s.query(User).filter_by(username=data.username).first(): raise HTTPException(409, "Користувач із таким логіном уже існує")
        s.add(User(username=data.username, full_name=data.full_name, role="manager", pw=hp(data.password), active=False)); s.commit()
        return {"ok": True}


@app.post("/api/me/password")
def my_password(data: dict, u=ANY):
    with Session() as s:
        o = s.get(User, u["id"])
        if not chk(str(data.get("old", "")), o.pw): raise HTTPException(400, "Поточний пароль невірний")
        new = str(data.get("new", ""))
        if len(new) < 6: raise HTTPException(400, "Новий пароль має містити щонайменше 6 символів")
        o.pw = hp(new); s.commit(); return {"ok": True}


@app.get("/api/managers", dependencies=[ANY])
def managers():
    with Session() as s:
        return [{"id": u.id, "full_name": u.full_name} for u in s.query(User).filter(User.role.in_(["manager", "admin"]), User.active == True)]  # noqa: E712


# --- користувачі (лише адміністратор) ---
@app.get("/api/users", dependencies=[Depends(need("admin"))])
def users():
    with Session() as s: return [d(u, "pw") for u in s.query(User).order_by(User.id)]


def save_user(s, u, data):
    u.username, u.full_name, u.role, u.active = data.username, data.full_name, data.role, data.active
    if data.password: u.pw = hp(data.password)
    elif not u.pw: raise HTTPException(422, "Вкажіть пароль")
    s.add(u); commit(s)
    for t, m in list(TOK.items()):
        if m["id"] == u.id:
            if not u.active: del TOK[t]
            else: m["role"], m["full_name"] = u.role, u.full_name
    return d(u, "pw")


@app.post("/api/users", status_code=201, dependencies=[Depends(need("admin"))])
def user_add(data: UserIn):
    with Session() as s: return save_user(s, User(pw=""), data)


@app.put("/api/users/{i}")
def user_edit(i: int, data: UserIn, me=Depends(need("admin"))):
    if i == me["id"] and (not data.active or data.role != "admin"): raise HTTPException(400, "Не можна заблокувати себе або зняти власну роль адміністратора")
    with Session() as s: return save_user(s, get_or_404(s, User, i), data)


# --- клієнти ---
@app.get("/api/clients", dependencies=[Depends(need("admin", "manager", "director"))])
def clients():
    with Session() as s: return [d(c) for c in s.query(Client).order_by(Client.id.desc())]


@app.post("/api/clients", status_code=201, dependencies=[W])
def client_add(data: ClientIn):
    with Session() as s:
        c = Client(**data.model_dump()); s.add(c); commit(s); return d(c)


@app.put("/api/clients/{i}", dependencies=[W])
def client_edit(i: int, data: ClientIn):
    with Session() as s:
        c = get_or_404(s, Client, i)
        for k, v in data.model_dump().items(): setattr(c, k, v)
        commit(s); return d(c)


@app.delete("/api/clients/{i}", status_code=204, dependencies=[W])
def client_del(i: int):
    with Session() as s:
        c = get_or_404(s, Client, i)
        if s.query(Sale).filter_by(client_id=i).first(): raise HTTPException(409, "У клієнта є оформлені продажі — видалення неможливе")
        s.query(TestDrive).filter_by(client_id=i).delete(); s.delete(c); s.commit()


# --- продажі ---
def sale_rows(s, df="", dt=""):
    q = s.query(Sale)
    if df: q = q.filter(Sale.date >= df)
    if dt: q = q.filter(Sale.date <= dt)
    cars, cl, us = ({o.id: o for o in s.query(M)} for M in (Car, Client, User))
    return [d(x) | {"car": f"{cars[x.car_id].brand} {cars[x.car_id].model} {cars[x.car_id].year}", "client": cl[x.client_id].full_name,
                    "manager": us[x.manager_id].full_name} for x in q.order_by(Sale.date.desc(), Sale.id.desc())]


@app.get("/api/sales", dependencies=[ANY])
def sales(date_from: str = "", date_to: str = ""):
    with Session() as s: return sale_rows(s, date_from, date_to)


@app.post("/api/sales", status_code=201)
def sale_add(data: SaleIn, u=Depends(need("admin", "manager"))):
    with Session() as s:
        car = get_or_404(s, Car, data.car_id, "Автомобіль не знайдено"); get_or_404(s, Client, data.client_id, "Клієнта не знайдено")
        if car.status == "sold": raise HTTPException(409, "Цей автомобіль уже продано")
        mid = u["id"] if u["role"] == "manager" else (data.manager_id or u["id"])
        get_or_404(s, User, mid, "Менеджера не знайдено")
        x = Sale(car_id=car.id, client_id=data.client_id, manager_id=mid, date=data.date, price=data.price, payment=data.payment)
        car.status = "sold"; s.add(x); commit(s)
        return d(x)


@app.delete("/api/sales/{i}", status_code=204, dependencies=[Depends(need("admin"))])
def sale_del(i: int):
    with Session() as s:
        x = get_or_404(s, Sale, i); car = s.get(Car, x.car_id)
        if car: car.status = "available"
        s.delete(x); s.commit()


# --- тест-драйви ---
def td_rows(s):
    cars, cl, us = ({o.id: o for o in s.query(M)} for M in (Car, Client, User))
    return [d(x) | {"car": f"{cars[x.car_id].brand} {cars[x.car_id].model}", "client": cl[x.client_id].full_name, "manager": us[x.manager_id].full_name}
            for x in s.query(TestDrive).order_by(TestDrive.start.desc())]


def td_check(s, data, u, skip=None):
    get_or_404(s, Car, data.car_id, "Автомобіль не знайдено"); get_or_404(s, Client, data.client_id, "Клієнта не знайдено")
    mid = u["id"] if u["role"] == "manager" else (data.manager_id or u["id"])
    get_or_404(s, User, mid, "Менеджера не знайдено")
    a = datetime.fromisoformat(data.start); b = a + timedelta(minutes=data.duration)
    if data.status != "Скасовано":
        for o in s.query(TestDrive).filter(TestDrive.status != "Скасовано", TestDrive.id != (skip or 0)):
            if o.car_id != data.car_id and o.manager_id != mid: continue
            oa = datetime.fromisoformat(o.start)
            if a < oa + timedelta(minutes=o.duration) and oa < b:
                raise HTTPException(409, "Конфлікт розкладу: " + ("автомобіль" if o.car_id == data.car_id else "менеджер") + f" зайнятий о {o.start.replace('T', ' ')}")
    return mid


@app.get("/api/testdrives", dependencies=[Depends(need("admin", "manager", "director"))])
def tds():
    with Session() as s: return td_rows(s)


@app.post("/api/testdrives", status_code=201)
def td_add(data: TDIn, u=Depends(need("admin", "manager"))):
    with Session() as s:
        mid = td_check(s, data, u); x = TestDrive(**data.model_dump(exclude={"manager_id"}), manager_id=mid); s.add(x); commit(s); return d(x)


@app.put("/api/testdrives/{i}")
def td_edit(i: int, data: TDIn, u=Depends(need("admin", "manager"))):
    with Session() as s:
        x = get_or_404(s, TestDrive, i); mid = td_check(s, data, u, i)
        for k, v in data.model_dump(exclude={"manager_id"}).items(): setattr(x, k, v)
        x.manager_id = mid; commit(s); return d(x)


@app.delete("/api/testdrives/{i}", status_code=204)
def td_del(i: int, u=Depends(need("admin", "manager"))):
    with Session() as s: s.delete(get_or_404(s, TestDrive, i)); s.commit()


# --- статистика та звіти ---
@app.get("/api/stats", dependencies=[ANY])
def stats(date_from: str = "", date_to: str = "", u=ANY):
    with Session() as s:
        cars = s.query(Car).all(); rows = sale_rows(s, date_from, date_to); tot = sum(r["price"] for r in rows)
        by_m, by_u = {}, {}
        for r in rows:
            by_m[r["date"][:7]] = by_m.get(r["date"][:7], 0) + r["price"]
            x = by_u.setdefault(r["manager"], {"manager": r["manager"], "count": 0, "sum": 0}); x["count"] += 1; x["sum"] += r["price"]
        now = datetime.now().strftime("%Y-%m-%dT%H:%M")
        up = [t for t in td_rows(s) if t["start"] >= now and t["status"] in ("Заплановано", "Підтверджено")][::-1][:5] if u["role"] in ("admin", "manager", "director") else []
        return {"cars": len(cars), "available": sum(c.status == "available" for c in cars), "reserved": sum(c.status == "reserved" for c in cars),
                "sold": sum(c.status == "sold" for c in cars), "clients": s.query(Client).count(), "sales": len(rows), "total": tot,
                "avg": tot / len(rows) if rows else 0, "planned_td": len(up), "by_month": [{"month": k, "sum": v} for k, v in sorted(by_m.items())],
                "by_manager": sorted(by_u.values(), key=lambda x: -x["sum"]), "recent_sales": rows[:6], "upcoming": up,
                "recent_cars": [dump(c) for c in sorted(cars, key=lambda c: -c.id)[:4]]}


@app.get("/api/reports/sales.csv", dependencies=[Depends(need("admin", "accountant", "director"))])
def csv_report(date_from: str = "", date_to: str = ""):
    with Session() as s: rows = sale_rows(s, date_from, date_to)
    out = io.StringIO(); w = csv.writer(out, delimiter=";"); w.writerow(["№", "Дата", "Автомобіль", "Клієнт", "Менеджер", "Оплата", "Сума, $"])
    for r in rows: w.writerow([r["id"], r["date"], r["car"], r["client"], r["manager"], r["payment"], r["price"]])
    return Response(("\ufeff" + out.getvalue()).encode("utf-8"), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=sales_report.csv"})


app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/", StaticFiles(directory="static", html=True), name="site")
