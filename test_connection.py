from pymongo import MongoClient

client = MongoClient(
    "mongodb://127.0.0.1:27017/",
    serverSelectionTimeoutMS=5000
)

try:
    client.admin.command("ping")
    print("MongoDB connection successful!")
    print("MongoDB version:", client.server_info()["version"])

except Exception as error:
    print("Connection failed:", error)

finally:
    client.close()