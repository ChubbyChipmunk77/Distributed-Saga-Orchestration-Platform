from pydantic import  BaseModel

# product data transfer object.
class ProductDTO(BaseModel):
    id: int
    title: str
    price: int=0 #this is default values.
    quantity: int=0

    