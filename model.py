import os
from sqlalchemy import create_engine, Column, Integer, String, Text, Float
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class DatabaseManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DatabaseManager, cls).__new__(cls)
            db_url = os.getenv("DATABASE_STRING")
            # pool_pre_ping ensures the connection is alive before using it
            cls._instance.engine = create_engine(db_url, pool_pre_ping=True, pool_recycle=3600)
            cls._instance.session_factory = sessionmaker(bind=cls._instance.engine)
            cls._instance.Session = scoped_session(cls._instance.session_factory)
        return cls._instance

    def get_session(self):
        return self._instance.Session()

# The script will create these tables automatically
class BN_DEPT(Base):
    __tablename__ = 'department'
    id = Column(Integer, primary_key=True, autoincrement=True)
    department_name = Column(String(255))
    department_code = Column(String(100), index=True)
    status = Column(String(10), default='N')

class BN_COURSE(Base):
    __tablename__ = 'course'
    id = Column(Integer, primary_key=True, autoincrement=True)
    department_id = Column(Integer)
    department_name = Column(String(255))
    department_code = Column(String(100))
    course_name = Column(String(255))
    course_code = Column(String(100), index=True)
    status = Column(String(10), default='N')

class BN_SECTION(Base):
    __tablename__ = 'section'
    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer)
    department_name = Column(String(255))
    department_code = Column(String(100))
    course_name = Column(String(255))
    course_code = Column(String(100))
    section_name = Column(String(255))
    section_code = Column(String(100), index=True)
    counter = Column(Integer)
    status = Column(String(10), default='N')


    
class BN_FinalData(Base):
    __tablename__ = 'final_data'
    id = Column(Integer, primary_key=True, autoincrement=True)
    term_name = Column(String(100))
    dept_name = Column(String(255))
    course_name = Column(String(255))
    section_name = Column(String(255))
    section_id = Column(Integer)
    book_name = Column(String(500))
    publisher = Column(String(255))
    author = Column(String(255))
    edition = Column(String(100))
    isbn = Column(String(50))
    
    # Add these missing columns:
    requirement_status = Column(String(100)) # This fixes your TypeError
    
    # Price columns
    rent_used_price = Column(Float)
    rent_new_price = Column(Float)
    by_used_price = Column(Float)
    by_new_price = Column(Float)
    text_book_price = Column(Float)
    
    result_url = Column(Text)
    result_data = Column(Text) # Stores raw analytics data
    price_status = Column(String(10), default='N')