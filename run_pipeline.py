from scraper_engine import BNScraper
from dotenv import load_dotenv
from model import DatabaseManager, Base

def main():
    print("🔥 Starting BNCollege Data Pipeline")
    load_dotenv()
    
    # Init DB
    db = DatabaseManager()
    print("🛠️ Checking database schema...")
    Base.metadata.create_all(db.engine)
    
    scraper = BNScraper()
    
    # Run Steps
    print("\n🚀 Stage 1: Departments")
    scraper.fetch_departments()
    
    print("\n🚀 Stage 2: Courses")
    scraper.fetch_courses()
    
    print("\n🚀 Stage 3: Sections")
    scraper.fetch_sections()
    
    print("\n🚀 Stage 4: Books (Metadata)")
    scraper.fetch_books()
    
    print("\n🚀 Stage 5: Prices (Strict API Fetch)")
    scraper.fetch_prices()
    
    print("\n🚀 Stage 6: Data Export")
    scraper.export_to_csv("output.csv")

    print("\n🎉 Pipeline Completed Successfully!")

if __name__ == "__main__":
    main()