import io
from PIL import Image
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException, File, UploadFile, Depends, Form, Query
from fastapi.responses import RedirectResponse
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from bson import ObjectId
from src.db import database
from src.schemas import User, Login, Job
from src.auth import hash, check_hash, get_current_user, create_access_token
from typing import Literal

app = FastAPI()

@app.post('/register')
async def register_user(user: User):
    try:
        collection = database["user"]

        exist = await collection.find_one({
            "$or": [
                {"name": user.name},
                {"email": user.email}
            ]
        })

        if exist:
            raise HTTPException(status_code=400, detail="User already exists!")

        password = hash(user.password)

        await collection.insert_one({
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "password": password,
            "field": [],
            "worked_at": [],
            "created_at": datetime.now(timezone.utc)
        })

        return {"message": "User registeration successfully"}

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error")

@app.post("/login")
async def login_user(login: Login):
    try:
        collection = database["user"]
        user = await collection.find_one({"email": login.email})

        if check_hash(login.password, user["password"]):
            token = create_access_token(user_id=str(user["_id"]))
        else:
            raise HTTPException(status_code=401, detail="Invalid Credential")

        return {"access_token": token}

    except HTTPException:
        raise

    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.post('/add-jobs')
async def add_job(
    job_listing: Job,
    current_user: User = Depends(get_current_user)
):
    try:
        user_collection = database["user"]
        collection = database["jobs"]

        user = await user_collection.find_one({"_id": ObjectId(current_user)})

        if user["role"] == "recruiter":
            await collection.insert_one({
                "title": job_listing.title,
                "description": job_listing.description,
                "field": job_listing.field,
                "pay": job_listing.pay,
                "currency": job_listing.currency
            })
        else:
            raise HTTPException(status_code=400, detail="Not Authorized")

        return {"Job Listed": job_listing.title}

    except HTTPException:
        raise

    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error")

@app.get('/')
async def load_jobs(user: User = Depends(get_current_user)):
    try:
        jobs = database["jobs"].aggregate([{
            "$sample": {
                "size": 100
            }
        }])
        user_collection = database["user"]

        user_fields = await user_collection.find_one({"_id": ObjectId(user)})
        user_fields = set(user_fields.get("fields", []))

        result = []

        async for job in jobs:
            job["_id"] = str(job["_id"])
            if not user_fields:
                result.append(job)
            else:
                job_field = job.get("field", [])
                if set(job_field) & user_fields:
                    result.append(job)

        result = list(result)
        return {
            "count": len(result),
            "jobs": result
        }

    except HTTPException:
        raise

    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error")