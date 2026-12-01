"""Точка входа для хостингов ботов (elitehost.uz и др.): python main.py"""
import asyncio

from bot.main import main

if __name__ == "__main__":
    asyncio.run(main())
