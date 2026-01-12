import requests
import re
import os
import urllib.parse
import pandas as pd
from sqlalchemy import func
from tqdm import tqdm
from model import DatabaseManager, BN_DEPT, BN_COURSE, BN_SECTION, BN_FinalData

class BNScraper:
    def __init__(self):
        self.db = DatabaseManager()
        self.session = requests.Session()
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "x-requested-with": "XMLHttpRequest",
            "content-type": "application/json",
        }
        self.campus = os.getenv("CAMPUS")
        self.term = os.getenv("TERM")
        self.term_name = os.getenv("TERM_NAME")

    def _remove_spaces(self, text):
        if not text: return ""
        return text.strip().replace('\n', '').replace('\t', '').replace('&nbsp;', ' ').strip()

    # --- STAGE 1: DEPARTMENTS ---
    def fetch_departments(self):
        url = f'https://utoledo.bncollege.com/course-material/findCourse?courseFinderSuggestion=SCHOOL_DEPARTMENT&campus={self.campus}&term={self.term}&oer=false'
        try:
            response = self.session.get(url, headers=self.headers)
            data = response.json()
            db_session = self.db.get_session()
            
            for item in data:
                exists = db_session.query(BN_DEPT).filter_by(department_code=item["code"]).first()
                if not exists:
                    db_session.add(BN_DEPT(department_name=item["name"], department_code=item["code"]))
            db_session.commit()
            print("✅ Departments synced.")
        except Exception as e:
            print(f"❌ Error in fetch_departments: {e}")

    # --- STAGE 2: COURSES ---
    def fetch_courses(self):
        db_session = self.db.get_session()
        depts = db_session.query(BN_DEPT).filter_by(status='N').all()
        
        for dept in depts:
            url = f'https://utoledo.bncollege.com/course-material/findCourse?courseFinderSuggestion=SCHOOL_COURSE&campus={self.campus}&term={self.term}&department={dept.department_code}&oer=false'
            try:
                response = self.session.get(url, headers=self.headers)
                data = response.json()
                for item in data:
                    db_session.add(BN_COURSE(
                        department_id=dept.id, department_name=dept.department_name,
                        department_code=dept.department_code, course_name=item["name"], course_code=item["code"]
                    ))
                dept.status = 'Y'
                db_session.commit()
            except Exception as e:
                db_session.rollback()
                print(f"❌ Error fetching courses: {e}")

    # --- STAGE 3: SECTIONS ---
    def fetch_sections(self):
        db_session = self.db.get_session()
        courses = db_session.query(BN_COURSE).filter_by(status='N').all()
        
        print(f"Processing sections for {len(courses)} courses...")
        for course in tqdm(courses, desc="Fetching Sections"):
            url = f'https://utoledo.bncollege.com/course-material/findCourse?courseFinderSuggestion=SCHOOL_COURSE_SECTION&campus={self.campus}&term={self.term}&department={course.department_code}&course={course.course_code}&oer=false'
            try:
                response = self.session.get(url, headers=self.headers)
                data = response.json()
                counter = 1
                for item in data:
                    db_session.add(BN_SECTION(
                        course_id=course.id, department_name=course.department_name,
                        department_code=course.department_code, course_name=course.course_name,
                        course_code=course.course_code, section_name=item["name"],
                        section_code=item["code"], counter=counter
                    ))
                    counter += 1
                course.status = 'Y'
                db_session.commit()
            except Exception as e:
                db_session.rollback()

    # --- STAGE 4: BOOKS (METADATA) ---
    def fetch_books(self):
        db_session = self.db.get_session()
        sections = db_session.query(BN_SECTION).filter_by(status='N').all()
        
        # Regex to find the JSON data block
        pattern_data = re.compile(r'<div\s*class="js-bned-cm-cached-product-analytics-data hidden">\s*(.*?)\s*</div>', re.DOTALL | re.IGNORECASE)
        pattern_no_books = re.compile(r'<h2>\s*(No\s*Course\s*Materials\s*Required|Course\s*Materials\s*Selection\s*Pending)\s*<\/h2>', re.DOTALL | re.IGNORECASE)

        print(f"Searching books for {len(sections)} sections...")
        for section in tqdm(sections, desc="Fetching Metadata"):
            max_counter = db_session.query(func.max(BN_SECTION.counter)).filter(BN_SECTION.course_id == section.course_id).scalar()
            dept_suffix = section.department_code.split('_')[-1]
            
            found_content = None
            final_book_url = ""

            # Try URL variations
            for i in range(0, 9):
                idx = int(section.counter) + (int(max_counter) if int(max_counter) != int(section.counter) else 0) + i
                course_param = f"{self.term}_{dept_suffix}_{section.course_code}_{idx}"
                book_url = f'https://utoledo.bncollege.com/course-material-caching/course?campus={self.campus}&term={self.term}&course={course_param}&section={section.section_code}&oer=false'
                
                try:
                    resp = self.session.get(book_url, headers=self.headers)
                    if pattern_no_books.search(resp.text) or pattern_data.search(resp.text):
                        found_content = resp.text
                        final_book_url = book_url
                        break
                except: continue

            if found_content:
                self._save_book_metadata(db_session, section, found_content, final_book_url, pattern_data)
                section.status = 'Y'
                db_session.commit()

    def _save_book_metadata(self, db_session, section, content, book_url, pattern):
        # 1. Use finditer to get all matches AND their positions
        matches = list(pattern.finditer(content))
        
        pattern_no_books = re.compile(r'<h2>\s*(No\s*Course\s*Materials\s*Required|Course\s*Materials\s*Selection\s*Pending)\s*<\/h2>', re.DOTALL | re.IGNORECASE)
        
        if pattern_no_books.search(content):
            db_session.add(BN_FinalData(
                term_name=self.term_name, dept_name=section.department_name, 
                course_name=section.course_name, section_name=section.section_name,
                section_id=section.id, result_url=book_url, price_status='Y', requirement_status="NO BOOKS REQUIRED"
            ))
            return

        last_pos = 0
        for match in matches:
            result_data = match.group(1)
            
            # 2. Slice the HTML!
            # The HTML info for a book appears BEFORE its JSON data block.
            # We take the text from the end of the previous match (last_pos) up to the start of this match.
            html_chunk = content[last_pos:match.start()]
            last_pos = match.end() # Update for next loop

            book_info = {
                'term_name': self.term_name, 'dept_name': section.department_name,
                'course_name': section.course_name, 'section_name': section.section_name,
                'section_id': section.id, 'result_url': book_url, 
                'result_data': result_data, 
                'price_status': 'N'
            }
            
            # Regex Extraction - NOTE: We search inside `html_chunk`, NOT `content`
            mappings = {
                'requirement_status': r'<div\s*class="badge".*?>\s*(.*?)\s*</div>',
                'isbn': r'data-code="courseMaterial.plp.isbn.thirteen".*?<span\s*class="value">(.*?)</span>',
                'publisher': r'data-code="courseMaterial.plp.publisher".*?<span\s*class="value">(.*?)</span>',
                'edition': r'data-code="courseMaterial.plp.edition".*?<span\s*class="value">(.*?)</span>',
                'author': r'data-code="courseMaterial.plp.textbook.by".*?</div>(.*?)</span>',
                'book_name': r'<span\s*class="js-bned-item-name-text">(.*?)</span>'
            }
            for key, regex in mappings.items():
                m = re.search(regex, html_chunk, re.DOTALL | re.IGNORECASE)
                if m: book_info[key] = self._remove_spaces(m.group(1))
            
            # 3. Fallback for "General Merchandise" (like Binders) that don't have standard HTML headers
            # If regex didn't find a name, try grabbing it from the JSON data we already have.
            if 'book_name' not in book_info or not book_info['book_name']:
                name_match = re.search(r'"productName"\s*:\s*"([^"]+)"', result_data)
                if name_match:
                    book_info['book_name'] = name_match.group(1)
            
            db_session.add(BN_FinalData(**book_info))

    # --- STAGE 5: PRICES (STRICT API + HTML PARSING) ---
    def fetch_prices(self):
        db_session = self.db.get_session()
        records = db_session.query(BN_FinalData).filter_by(price_status='N').all()
        
        if not records:
            print("No price records to process.")
            return

        print(f"📊 Fetching live prices for {len(records)} books...")
        pbar = tqdm(total=len(records), desc="Processing Prices", unit="book")

        for i, record in enumerate(records):
            if not record.result_data:
                record.price_status = 'Y'
                pbar.update(1)
                continue

            try:
                # 1. Get Course Value from URL
                parsed_url = urllib.parse.urlparse(record.result_url)
                query_params = urllib.parse.parse_qs(parsed_url.query)
                course_value = query_params.get('course', [None])[0]

                if not course_value:
                    record.price_status = 'Y'
                    pbar.update(1)
                    continue

                # 2. Get Product ID (_used then _new)
                product_id = None
                used_match = re.search(r'"productID"\s*:\s*"([^"]+_used)"', record.result_data)
                product_id = used_match.group(1) if used_match else None
                
                if not product_id:
                    new_match = re.search(r'"productID"\s*:\s*"([^"]+_new)"', record.result_data)
                    product_id = new_match.group(1) if new_match else None

                # Fallback for Merchandise/Digital that doesn't follow _used/_new pattern
                if not product_id:
                     raw_id_match = re.search(r'"productID"\s*:\s*"([^"]+)"', record.result_data)
                     product_id = raw_id_match.group(1) if raw_id_match else None

                if not product_id:
                    record.price_status = 'Y'
                    pbar.update(1)
                    continue

                # 3. Request Price API
                price_url = f'https://utoledo.bncollege.com/cmlp-product-price/{product_id}?campusCode={self.campus}&termCode={self.term}&courseCode={course_value}'
                response = self.session.get(price_url, headers=self.headers)
                
                if response.status_code == 200:
                    data = response.json()
                    
                    # 4. Parse HTML inside 'cmlpPrice'
                    if 'cmlpPrice' in data and 'html' in data['cmlpPrice']:
                        html_content = data['cmlpPrice']['html']
                        # Split by option div
                        option_blocks = re.split(r'<div[^>]*class="[^"]*bned-variant-option', html_content)

                        for block in option_blocks:
                            if not block.strip(): continue

                            # CRITERIA 1: Must find $ price
                            price_match = re.search(r'class="variantPriceText"[^>]*>\s*(\$[\d\.,]+)', block)
                            if not price_match: continue
                                
                            raw_price = price_match.group(1).replace('$', '').replace(',', '').strip()
                            try:
                                price = float(raw_price)
                            except ValueError: continue

                            # CRITERIA 2: Strict Label Match
                            if re.search(r'>\s*Used Print\s*<', block, re.IGNORECASE):
                                record.by_used_price = price
                            elif re.search(r'>\s*New Print\s*<', block, re.IGNORECASE):
                                record.by_new_price = price
                            elif re.search(r'>\s*Used Print Rental\s*<', block, re.IGNORECASE) or \
                                 re.search(r'>\s*Used Rental\s*<', block, re.IGNORECASE):
                                record.rent_used_price = price
                            elif re.search(r'>\s*New Print Rental\s*<', block, re.IGNORECASE) or \
                                 re.search(r'>\s*New Rental\s*<', block, re.IGNORECASE):
                                record.rent_new_price = price

                    record.price_status = 'Y'

                pbar.update(1)
                if i % 20 == 0:
                    db_session.commit()

            except Exception as e:
                db_session.rollback()
                tqdm.write(f"❌ Error fetching price for ID {record.id}: {e}")
                pbar.update(1)

        pbar.close()
        try:
            db_session.commit()
            print("✅ Price updates completed.")
        except Exception as e:
             print(f"❌ Final commit failed: {e}")

    # --- STAGE 6: EXPORT TO CSV (PANDAS) ---
    def export_to_csv(self, filename="output.csv"):
        print(f"📂 Exporting data to {filename} using Pandas...")
        try:
            db_session = self.db.get_session()
            query = db_session.query(BN_FinalData).statement
            df = pd.read_sql(query, db_session.bind)
            
            if df.empty:
                print("⚠️ No records found.")
                return

            # Column Ordering
            target_cols = [
                'id', 'term_name', 'dept_name', 'course_name', 'section_name',
                'book_name', 'publisher', 'author', 'edition', 'isbn', 'requirement_status',
                'by_new_price', 'by_used_price', 'rent_new_price', 'rent_used_price', 'text_book_price',
                'result_url'
            ]
            
            # Select valid columns
            valid_cols = [c for c in target_cols if c in df.columns]
            df = df[valid_cols]

            df.to_csv(filename, index=False, encoding='utf-8')
            print(f"✅ Successfully exported {len(df)} records to {filename}")

        except Exception as e:
            print(f"❌ Export failed: {e}")