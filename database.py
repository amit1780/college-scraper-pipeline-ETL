import mysql.connector
from dotenv import dotenv_values
#conda create --name scraper python=3.9

class Database:
    def __init__(self):
        # Load environment variables from .env file
        self.config = dotenv_values(".env")
        self.cnx = None
        self.cursor = None
       

    def connect(self):
        # Create a MySQL connection
        #(user='root', password='',host='localhost', database='jobpost')
        self.cnx = mysql.connector.connect(
            host=self.config['DB_HOST'],
           # port=self.config['DB_PORT'],
            user=self.config['DB_USER'],
            password=self.config['DB_PASSWORD'],
            database=self.config['DB_NAME']
        )
        self.cursor = self.cnx.cursor(dictionary=True)


    def disconnect(self):
        # Close the connection
        self.cursor.close()
        self.cnx.close()

    def execute_query(self, query):
        # Execute a SQL query
        self.cursor.execute(query)
        result = self.cursor.fetchall()
        return result