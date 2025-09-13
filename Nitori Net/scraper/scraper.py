from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import pandas as pd
from datetime import datetime
import requests, json
from deep_translator import GoogleTranslator
import shutil
import os
from typing import Optional, List, Dict, Any, Tuple


class Scraper:
    def __init__(self, output_file: str = "nitori_products_backup.csv"):
        self.driver: Optional[webdriver.Chrome] = None
        self.data: List[Dict[str, Any]] = []
        self.output_file = output_file

    def translate_text(self, text, source_lang="ja", target_lang="en"):
        """Translation function (Deep Translator with Google)"""
        if not text.strip():
            return text
        try:
            translator = GoogleTranslator(source=source_lang, target=target_lang)
            return translator.translate(text)
        except Exception:
            return text

    def safe_get(self, driver: webdriver.Chrome, url: str, retries: int = 3, wait: int = 5) -> bool:
        """Safe navigation wrapper"""
        for attempt in range(retries):
            try:
                driver.get(url)
                time.sleep(wait)  # let JS load
                return True
            except TimeoutException:
                print(f"⚠️ Timeout loading {url}, retry {attempt+1}/{retries}")
                driver.execute_script(f"window.location.href='{url}';")
                time.sleep(wait)
        return False

    def setup_driver(self):
        """Setup Selenium Chrome driver"""
        print("🚀 Setting up Chrome driver...")
        chrome_options = Options()
        chrome_options.add_argument("--headless")  # Run in headless mode for stability
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("--disable-plugins")
        chrome_options.add_argument("--disable-images")  # Speed up loading
        chrome_options.add_argument("--window-size=1920,1080")

        try:
            # Find Chromium binary dynamically
            chromium_path = shutil.which("chromium")
            if chromium_path:
                chrome_options.binary_location = chromium_path
                print(f"✅ Found Chromium at: {chromium_path}")
            else:
                print("⚠️ Chromium binary not found, using default")
            
            # Use ChromeDriverManager to automatically download and manage ChromeDriver
            service = Service(ChromeDriverManager().install())
            
            # Additional Chrome options for better compatibility
            chrome_options.add_argument("--no-first-run")
            chrome_options.add_argument("--disable-default-apps")
            chrome_options.add_argument("--disable-web-security")
            chrome_options.add_argument("--allow-running-insecure-content")
            chrome_options.add_argument("--disable-features=VizDisplayCompositor")
            
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.driver.set_page_load_timeout(30)
            print("✅ Chrome driver initialized successfully")
        except Exception as e:
            print(f"❌ Failed to initialize Chrome driver: {e}")
            print("Trying fallback approach...")
            try:
                # Fallback: try without webdriver-manager
                chrome_options.add_argument("--disable-web-security")
                chrome_options.add_argument("--allow-running-insecure-content")
                self.driver = webdriver.Chrome(options=chrome_options)
                self.driver.set_page_load_timeout(30)
                print("✅ Chrome driver initialized successfully with fallback")
            except Exception as e2:
                print(f"❌ Fallback also failed: {e2}")
                raise e2

    def get_categories(self) -> List[Tuple[str, str]]:
        """Get category links from main page"""
        if not self.driver:
            raise Exception("Driver not initialized")
            
        url = "https://www.nitori-net.jp/ec/"
        print(f"🌐 Loading main page: {url}")
        if self.safe_get(self.driver, url):
            print("✅ Main page loaded successfully")
        else:
            print("❌ Failed to load main page")
            raise Exception("Failed to load main page")

        # --- Remove Buyee popup ---
        try:
            iframe = self.driver.find_element(By.ID, "buyee-bcFrame")
            self.driver.execute_script("arguments[0].remove();", iframe)
            print("✅ Removed Buyee popup iframe")
        except:
            print("⚠️ No Buyee popup iframe found")

        time.sleep(3)

        # --- Collect category links (text + href) ---
        print("🔍 Looking for category elements...")
        categories = self.driver.find_elements(By.CSS_SELECTOR, "a.category-list_item")
        print(f"🔍 Found {len(categories)} category elements with selector 'a.category-list_item'")

        if not categories:
            # Try alternative selectors
            print("🔍 Trying alternative category selectors...")
            categories = self.driver.find_elements(By.CSS_SELECTOR, "[class*='category']")
            print(f"🔍 Found {len(categories)} elements with 'category' in class")

        category_links = []
        for c in categories:
            label = c.text.strip()
            href = c.get_attribute("href")
            if label and href:
                category_links.append((label, href))
                print(f"📂 Found category: {label} → {href}")

        print(f"\n✅ Total {len(category_links)} categories found")
        return category_links

    def extract_product_data(self, product_element, category_name: str) -> Optional[Dict[str, Any]]:
        """Extract data from a single product element"""
        try:
            # Helper function to extract text from nested font tags
            def extract_font_text(element):
                try:
                    # Try to get text from nested font tags first
                    font_elements = element.find_elements(By.TAG_NAME, "font")
                    if font_elements:
                        # Get text from the innermost font tag
                        return font_elements[-1].text.strip()
                    else:
                        # Fallback to regular text extraction
                        return element.text.strip()
                except:
                    return ""
            
            # Extract SELLER from brand-info (translate to English)
            seller = "NA"
            try:
                seller_elem = product_element.find_element(By.CSS_SELECTOR, "div.brand-info div.brand-name")
                seller_text = extract_font_text(seller_elem)
                if seller_text:
                    seller = self.translate_text(seller_text)
                else:
                    seller = "Nitori"  # Default fallback
            except:
                seller = "Nitori"  # Default fallback
            
            # Extract PROD_DESCRIPTION from item-label-title (translate to English)
            prod_description = "NA"
            try:
                desc_elem = product_element.find_element(By.CSS_SELECTOR, "div.item-label-title.body-S")
                desc_text = extract_font_text(desc_elem)
                if desc_text:
                    prod_description = self.translate_text(desc_text)
            except:
                pass

            # Extract DISCOUNT_STATUS from sr-price-reduction-text (translate to English or NA)
            discount_status = "NA"
            try:
                discount_elem = product_element.find_element(By.CSS_SELECTOR, "div.sr-price-reduction-text")
                discount_text = extract_font_text(discount_elem)
                if discount_text:
                    discount_status = self.translate_text(discount_text)
            except:
                pass

            # Extract RATINGS from cx-star-rating --star-fill CSS property
            rating = "NA"
            try:
                # Look for cx-star-rating element which contains the actual rating value
                star_rating_elem = product_element.find_element(By.CSS_SELECTOR, "cx-star-rating")
                style_attr = star_rating_elem.get_attribute("style")
                
                if style_attr and "--star-fill:" in style_attr:
                    # Extract --star-fill value like: "4.551018238067627"
                    star_fill_part = style_attr.split("--star-fill:")[1].split(";")[0].strip()
                    try:
                        rating = float(star_fill_part)
                    except ValueError:
                        rating = "NA"
            except:
                # If no cx-star-rating element found, rating stays "NA"
                pass

            # Extract PRICE from price-from span (handle ~ separator for range)
            price_low, price_high = None, None
            try:
                price_elem = product_element.find_element(By.CSS_SELECTOR, "span.price-from")
                price_text = extract_font_text(price_elem)
                
                # Remove currency symbols and clean up
                price_clean = price_text.replace("yen", "").replace("円", "").replace("￥", "").replace(",", "").strip()
                
                # Handle price range with ~ separator
                if "~" in price_clean or "～" in price_clean:
                    # Price range format: "46,990 ~ 94,990"
                    separator = "～" if "～" in price_clean else "~"
                    price_parts = price_clean.split(separator)
                    
                    if len(price_parts) == 2:
                        try:
                            price_low = float(price_parts[0].strip())
                            price_high = float(price_parts[1].strip())
                        except:
                            pass
                else:
                    # Single price - assign same value to both low and high
                    try:
                        price_single = float(price_clean)
                        price_low = price_high = price_single
                    except:
                        pass
            except:
                pass

            # Extract NO_REVIEWS from body-S div - keep as integer, do NOT translate
            reviews = 0
            try:
                # Look for review count in parentheses like "(236)" - check multiple possible locations
                review_selectors = [
                    "div.body-S",           # Main selector
                    ".body-S",              # Alternative class
                    "div[class*='body']",   # Any div with 'body' in class
                    "span.body-S",          # Could be span instead of div
                ]
                
                for selector in review_selectors:
                    review_elems = product_element.find_elements(By.CSS_SELECTOR, selector)
                    for review_elem in review_elems:
                        review_text = extract_font_text(review_elem)
                        # Look for parentheses with numbers like "(236)" or "（236）"
                        if ("(" in review_text and ")" in review_text) or ("（" in review_text and "）" in review_text):
                            # Extract number from regular or Japanese parentheses
                            if "(" in review_text:
                                number_text = review_text.split("(")[1].split(")")[0].strip()
                            else:
                                number_text = review_text.split("（")[1].split("）")[0].strip()
                            
                            if number_text.isdigit():
                                reviews = int(number_text)
                                break
                    if reviews > 0:  # Found valid review count, stop searching
                        break
            except:
                pass

            # Return product data
            return {
                "scrape_datetime": datetime.now().isoformat(),
                "PRODUCT_CATEGORY": category_name,
                "SELLER": seller,
                "PROD_DESCRIPTION": prod_description,
                "DISCOUNT_STATUS": discount_status,
                "PRICE_LOW": price_low,
                "PRICE_HIGH": price_high,
                "RATINGS": rating,
                "NO_REVIEWS": reviews
            }

        except Exception as e:
            print(f"   ⚠️ Failed to scrape a product: {e}")
            return None

    def scrape_category(self, category_info: Tuple[str, str], cat_idx: int) -> None:
        """Scrape all pages from a single category"""
        if not self.driver:
            raise Exception("Driver not initialized")
            
        label, link = category_info
        print(f"\n🔎 Category {cat_idx}: {label} → {link}")
        category_name = self.translate_text(label)
        
        # Count products extracted for this category
        products_before = len(self.data)
        page = 1
        
        # Smart pagination loop - continue until no products or less than 60 products found
        while True:
            # Construct page URL by incrementing page number
            if page == 1:
                page_url = link  # Use original URL for first page
            else:
                # Replace the page number at the end of URL (e.g., /1 becomes /2, /3, etc.)
                page_url = link.rstrip('/1') + f'/{page}'
            
            print(f"   📄 Page {page}: {page_url}")
            self.driver.get(page_url)
            time.sleep(3)  # Wait for page to load
            
            # Find products on this page using correct selector within search-list
            products = self.driver.find_elements(By.CSS_SELECTOR, "div.search-list div.col.pt-3")
            
            # If no products found, retry a few times before giving up (fixes false "no products" detection)
            if not products:
                print(f"   ⚠️ No products found on page {page}, retrying...")
                retry_count = 0
                max_retries = 3
                
                while retry_count < max_retries and not products:
                    retry_count += 1
                    time.sleep(5)  # Wait longer for page to load
                    print(f"   🔄 Retry {retry_count}/{max_retries} for page {page}")
                    
                    # Reload the page
                    if self.driver:
                        self.driver.get(page_url)
                        time.sleep(5)
                        
                        # Try to find products again
                        products = self.driver.find_elements(By.CSS_SELECTOR, "div.search-list div.col.pt-3")
            
                # If still no products after retries, this category is finished
                if not products:
                    print(f"   ✅ No products found on page {page} after {max_retries} retries, category completed")
                    break
                
            print(f"   📄 Found {len(products)} products on page {page}")

            # Extract data from products on this page
            for p in products:
                product_data = self.extract_product_data(p, category_name)
                if product_data:
                    self.data.append(product_data)
            
            # Save progress after each page (backup in case of crashes)
            if self.data:  # Only save if we have data
                df_backup = pd.DataFrame(self.data)
                df_backup.to_csv(self.output_file, index=False, encoding="utf-8-sig")
                print(f"   💾 Progress saved after page {page}: {len(self.data)} total products backed up")
            
            # If less than 60 products found, this is the last page for this category
            if len(products) < 60:
                print(f"   ✅ Found {len(products)} products (less than 60), this is the last page for this category")
                break
            
            # Move to next page
            page += 1
            
        # Show how many products were successfully extracted for this category
        products_extracted = len(self.data) - products_before
        print(f"   ✅ Successfully extracted {products_extracted} products from {label}")

    def run(self) -> None:
        """Main method to run the entire scraping process"""
        try:
            # Setup Chrome driver
            self.setup_driver()
            
            # Get category links
            category_links = self.get_categories()
            
            # Scrape data from all categories with pagination
            for cat_idx, category_info in enumerate(category_links, start=1):
                self.scrape_category(category_info, cat_idx)

            # Final completion message
            print(f"\n✅ Scraping completed! Total {len(self.data)} products saved in {self.output_file}")

        except Exception as e:
            print(f"❌ Script error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            try:
                if self.driver:
                    self.driver.quit()
                    print("🔒 Browser closed")
            except:
                pass