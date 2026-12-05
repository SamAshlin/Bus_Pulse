import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.getenv(
    "MONGODB_URI",
    "mongodb://localhost:27017"
)

DATABASE_NAME = os.getenv(
    "DATABASE_NAME",
    "bus_aggregator"
)

client = MongoClient(MONGODB_URI)

db = client[DATABASE_NAME]

searches_collection = db["searches"]