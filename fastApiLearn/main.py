from fastapi import FastAPI, Request
from mockData import Data

app = FastAPI();

@app.get("/")
def home():
    return "Welcome home"

@app.get("/contacts")
def contacts():
    return "contacts Us: 8913411083"


@app.get("/products")
def listProducts():
    return Data

###Path params...
@app.get("/product/{product_id}")
def get_one_product(product_id:int):
    for item in Data:
        if item["id"] == product_id:
            return item

    return {
        "error": "product not found"
    }

#http://localhost:8000/greet?name=fani&age=18
#exmaple of query params.
@app.get("/wish_birthday")
def wish(name:str, age:int):
    return f"Hello {name}, Congrats on your {age} birthday"


# this way if we have mutliple query params doesnt need to mention every one of them.
@app.get("/greet")
def greet(request:Request):
    user_req = dict(request.query_params) #converts the object into the dictionary.
    name = user_req.get("name");
    festival = user_req.get("wish");
    return f"Welcome {name}, Happy {festival}!!"

