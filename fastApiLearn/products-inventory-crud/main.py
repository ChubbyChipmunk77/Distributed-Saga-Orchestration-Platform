from fastapi import FastAPI, Request, HTTPException
from mockData import Data
from dtos import ProductDTO
from fastapi import status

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

@app.post("/create_product")
def create_product(item: ProductDTO):
    product_data = item.model_dump()
    Data.append(product_data);
    return {"status" : "Item created!!",
        "products" : Data}


@app.put("/update_product/{product_id}", status_code=status.HTTP_200_OK)
def update_product(item: ProductDTO, product_id:int):
    for index, product in enumerate(Data):
        if product_id == product.get("id"):
            product_data = item.model_dump();
            Data[index] = product_data

            return {
                "status": "Update successful",
                "data": Data
            }

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
        detail="Product not found")

@app.delete("/delete_product/{product_id}", status_code=status.HTTP_200_OK)
def delete_product(product_id: int):
    for index, OneProduct in enumerate(Data):
        if product_id == OneProduct.get("id"):
            deleted_item = Data.pop(index)
            return {
                "status": "Item successfully deleted",
                "deleted_item": deleted_item
            }

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
        detail= f"Product not found: {product_id}")
