"""
Module d'utilitaires pour l'API Roblox
"""
import aiohttp
from typing import Optional, Dict

class RobloxAPI:
    BASE_URL = "https://users.roblox.com/v1"
    
    @staticmethod
    async def get_user_info(user_id: int) -> Optional[Dict]:
        """Récupère les informations d'un utilisateur Roblox par son ID"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{RobloxAPI.BASE_URL}/users/{user_id}") as response:
                    if response.status == 200:
                        return await response.json()
        except Exception:
            pass
        return None
    
    @staticmethod
    async def get_user_by_username(username: str) -> Optional[Dict]:
        """Récupère les informations d'un utilisateur Roblox par son nom d'utilisateur"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{RobloxAPI.BASE_URL}/usernames/users",
                    json={"usernames": [username], "excludeBannedUsers": False}
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get("data") and len(data["data"]) > 0:
                            user_id = data["data"][0]["id"]
                            return await RobloxAPI.get_user_info(user_id)
        except Exception:
            pass
        return None
    
    @staticmethod
    async def get_user_avatar(user_id: int) -> Optional[str]:
        """Récupère l'URL de l'avatar d'un utilisateur Roblox"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size=150x150&format=Png") as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get("data") and len(data["data"]) > 0:
                            return data["data"][0]["imageUrl"]
        except Exception:
            pass
        return None

