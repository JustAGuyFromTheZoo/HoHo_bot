"""
Миграция PostgreSQL: добавление поля deadline в таблицу rooms
"""
import asyncio
import asyncpg
from config import DATABASE_URL

async def migrate():
    """Добавить колонку deadline в таблицу rooms (PostgreSQL)"""
    try:
        # Парсим URL для asyncpg
        # Формат: postgresql+asyncpg://user:pass@host:port/dbname
        db_url = DATABASE_URL.replace('postgresql+asyncpg://', 'postgresql://')
        
        conn = await asyncpg.connect(db_url)
        
        try:
            # Проверяем, существует ли колонка
            result = await conn.fetchval("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name='rooms' AND column_name='deadline'
            """)
            
            if result is None:
                print("Добавляем колонку deadline...")
                await conn.execute("ALTER TABLE rooms ADD COLUMN deadline TIMESTAMP NULL")
                print("✅ Колонка deadline добавлена успешно!")
            else:
                print("ℹ️ Колонка deadline уже существует")
        
        finally:
            await conn.close()
    
    except Exception as e:
        print(f"❌ Ошибка миграции: {e}")
        print(f"\nПопробуйте выполнить SQL вручную:")
        print("ALTER TABLE rooms ADD COLUMN deadline TIMESTAMP NULL;")

if __name__ == "__main__":
    asyncio.run(migrate())
