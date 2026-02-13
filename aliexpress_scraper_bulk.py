"""
AliExpress Web Scraping Module - Bulk Edition
Uses Playwright (sync) to scrape 50-100 products with longer delays for stability.
"""

import logging
import random
import time
from dataclasses import dataclass
from typing import Optional, List
from datetime import datetime

from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext


# ============================================================================
# Configuration - BULK EDITION (50-100 products, 8-12 second delays)
# ============================================================================
HEADLESS_MODE = False
VIEWPORT_WIDTH = 1920
VIEWPORT_HEIGHT = 1080
SEARCH_QUERY = "laptop"
MAX_PRODUCTS = 100  # Increased from 20 for bulk scraping
DELAY_MIN = 8       # Increased from 5 for better stability
DELAY_MAX = 12      # Increased from 8 to avoid detection
TIMEOUT_MS = 30000
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


# ============================================================================
# Logging Setup
# ============================================================================
def setup_logger(name: str) -> logging.Logger:
    """Configure logger with console and file output."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler - separate log file for bulk scraper
    file_handler = logging.FileHandler("aliexpress_scraper_bulk.log", mode="a")
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)

    return logger


logger = setup_logger(__name__)


# ============================================================================
# Data Models
# ============================================================================
@dataclass
class Product:
    """Product data model."""

    title: Optional[str]
    price: Optional[str]
    rating: Optional[str]
    review_count: Optional[str]
    url: Optional[str]
    image_url: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "title": self.title,
            "price": self.price,
            "rating": self.rating,
            "review_count": self.review_count,
            "url": self.url,
            "image_url": self.image_url,
        }


# ============================================================================
# Utility Functions
# ============================================================================
def random_delay(min_seconds: int = DELAY_MIN, max_seconds: int = DELAY_MAX) -> None:
    """Add random delay between actions to avoid detection."""
    delay = random.uniform(min_seconds, max_seconds)
    logger.debug(f"Waiting {delay:.2f} seconds before next action")
    time.sleep(delay)


def check_for_blocks(page: Page) -> bool:
    """Check if page is blocked or showing captcha."""
    # Check for actual blocking/challenge pages (more specific)
    try:
        # Look for specific captcha challenge elements
        if page.query_selector('[data-testid="captcha"]'):
            logger.warning("Captcha challenge detected")
            return True
        
        if page.query_selector('.geetest_box'):
            logger.warning("GeeTest captcha detected")
            return True
            
        # Only block on explicit 403 page (not 429, which might still load content)
        if "403 Forbidden" in page.content():
            logger.warning("HTTP 403 Forbidden page detected")
            return True
            
    except Exception as e:
        logger.debug(f"Error checking for blocks: {e}")
    
    return False


# ============================================================================
# Browser Operations
# ============================================================================
def initialize_browser():
    """Initialize Playwright browser with proper configuration."""
    logger.info("Initializing Playwright browser...")
    playwright = sync_playwright().start()

    browser = playwright.chromium.launch(
        headless=HEADLESS_MODE,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--disable-sync",
            "--disable-plugins",
            "--no-default-browser-check",
        ],
    )

    context = browser.new_context(
        viewport={"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT},
        user_agent=USER_AGENT,
        locale="en-US",
        timezone_id="America/New_York",
        ignore_https_errors=True,
    )

    # Add minimal stealth properties
    context.add_init_script(
        """Object.defineProperty(navigator, 'webdriver', {get: () => false})"""
    )

    page = context.new_page()
    page.set_default_timeout(TIMEOUT_MS)

    logger.info("Browser initialized successfully")
    return playwright, browser, context, page


def navigate_to_aliexpress(page: Page, search_query: str) -> bool:
    """Navigate to AliExpress and search for products."""
    try:
        logger.info(f"Navigating to AliExpress search for: '{search_query}'")
        home_url = "https://www.aliexpress.com/"
        
        # Navigate to home first to establish session
        logger.info("Loading AliExpress homepage...")
        try:
            page.goto(home_url, wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            logger.warning(f"Timeout or error on homepage: {e}")
            pass
        
        random_delay(3, 4)  # Slightly longer delay on home page
        
        # Now search for products
        search_url = f"https://www.aliexpress.com/w/wholesale-{search_query}.html"
        logger.info(f"Navigating to search results for: '{search_query}'")
        try:
            page.goto(search_url, wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            logger.warning(f"Timeout on search page: {e}")
            pass
        
        # Wait longer for page to stabilize
        logger.debug("Waiting for page to stabilize...")
        page.wait_for_timeout(4000)  # Longer stabilization for bulk
        random_delay(4, 5)

        if check_for_blocks(page):
            logger.error("Page blocked or captcha detected")
            return False

        logger.info("Successfully loaded AliExpress search page")
        return True

    except Exception as e:
        logger.error(f"Error navigating to AliExpress: {e}")
        return False


# ============================================================================
# Data Extraction
# ============================================================================
def scroll_page_to_load_products(page: Page, max_products: int = MAX_PRODUCTS) -> None:
    """Scroll down page multiple times to load more products via lazy loading."""
    logger.info(f"Scrolling page to load products (target: {max_products})...")
    
    scroll_count = 0
    max_scrolls = 10  # Maximum scroll iterations
    previous_height = 0
    
    try:
        while scroll_count < max_scrolls:
            # Get current number of products
            try:
                current_products = page.query_selector_all("[class*='search-item']")
                current_count = len(current_products)
                logger.info(f"Scroll {scroll_count + 1}: {current_count} products loaded")
                
                # Stop if we have enough products
                if current_count >= max_products:
                    logger.info(f"Reached target of {max_products} products")
                    break
            except:
                current_count = 0
            
            # Scroll down
            page.evaluate("window.scrollBy(0, document.documentElement.scrollHeight)")
            logger.debug(f"Scrolling down... (iteration {scroll_count + 1})")
            
            # Wait for new content to load
            page.wait_for_timeout(2000)
            random_delay(2, 3)
            
            scroll_count += 1
            
            # Check if page height changed (more content loaded)
            current_height = page.evaluate("document.documentElement.scrollHeight")
            if current_height == previous_height and scroll_count > 2:
                logger.info("No new content loaded, stopping scroll")
                break
            previous_height = current_height
            
    except Exception as e:
        logger.warning(f"Error during scrolling: {e}")


def extract_products(page: Page, max_products: int = MAX_PRODUCTS) -> List[Product]:
    """Extract product information from the search results page."""
    products = []

    try:
        logger.info(f"Starting product extraction (max {max_products} products)")

        # First, scroll page to load more products
        scroll_page_to_load_products(page, max_products)
        
        random_delay(2, 3)

        # Try multiple selectors as AliExpress changes DOM frequently
        selectors = [
            "[class*='search-item']",
            ".search-item-card-wrapper",
            "[class*='product']",
            "div[class*='item']",
            "a[href*='/item/']",
        ]
        
        product_elements = []
        selector_used = None
        for selector in selectors:
            try:
                logger.debug(f"Trying selector: {selector}")
                product_elements = page.query_selector_all(selector)
                if product_elements:
                    selector_used = selector
                    logger.info(f"Found {len(product_elements)} items using selector: {selector}")
                    break
            except Exception as e:
                logger.debug(f"Selector failed: {selector} - {e}")
                continue
        
        if not product_elements:
            # Last resort: look for links that might be products
            try:
                logger.warning("No specific product selectors worked, trying generic links")
                product_elements = page.query_selector_all("a[class*='organic']")
                if product_elements:
                    selector_used = "a[class*='organic']"
                    logger.info(f"Found {len(product_elements)} elements via fallback selector")
            except Exception as e:
                logger.error(f"Fallback selector also failed: {e}")
        
        if not product_elements:
            logger.warning("No product elements found on page after trying all selectors")
            return products
            
        random_delay(3, 4)

        # Found all product items
        logger.info(f"Starting extraction from {len(product_elements)} product elements")

        for idx, element in enumerate(product_elements):
            if len(products) >= max_products:
                logger.info(f"Reached maximum product limit: {max_products}")
                break

            try:
                product = extract_single_product(element, idx + 1)
                if product and product.title:
                    products.append(product)
                    logger.info(
                        f"Extracted product {len(products)}: {product.title[:50]}..."
                    )
                else:
                    logger.debug(f"Skipped incomplete product at index {idx}")

            except Exception as e:
                logger.warning(f"Error extracting product at index {idx}: {e}")
                continue

        logger.info(f"Successfully extracted {len(products)} products")
        return products

    except Exception as e:
        logger.error(f"Error during product extraction: {e}")
        return products


def extract_single_product(element, position: int) -> Optional[Product]:
    """Extract data from a single product element."""
    try:
        # Title - look for h2, h3, or heading text
        title = None
        title_selectors = [
            "h3",
            "h2",
            "[role='heading']",
            "div[title]",
        ]
        for selector in title_selectors:
            try:
                title_elem = element.query_selector(selector)
                if title_elem:
                    text = title_elem.text_content().strip()
                    # Skip if text is too short or looks like metadata
                    if text and len(text) > 10 and not text.isdigit():
                        title = text
                        break
            except:
                continue

        # Get URL from the top-level <a> tag if available
        url = None
        try:
            link_elem = element.query_selector("a")
            if link_elem:
                href = link_elem.get_attribute("href")
                if href:
                    # Fix relative URLs
                    if href.startswith("//"):
                        url = "https:" + href
                    elif href.startswith("/"):
                        url = "https://www.aliexpress.com" + href
                    else:
                        url = href
        except:
            pass

        # Price - look for price patterns
        price = None
        try:
            # Try to find price by looking at all text content and filtering
            all_text = element.text_content()
            # Look for currency codes and numbers
            import re
            price_match = re.search(r'(USD|MAD|EUR|CNY|GBP|JPY|RUB)\s*[\d,.]+', all_text)
            if price_match:
                price = price_match.group()
        except:
            pass

        # Rating - look for star ratings or review patterns
        rating = None
        try:
            all_text = element.text_content()
            # Look for rating patterns like "4.5" or "4,5"
            import re
            rating_match = re.search(r'\d+[.,]\d+\s*(star|★|⭐)', all_text, re.IGNORECASE)
            if not rating_match:
                # Try just number pattern
                rating_match = re.search(r'(\d+[.,]\d+)(?=\s|$)', all_text)
            if rating_match:
                rating = rating_match.group(1) if rating_match.groups() else rating_match.group()
        except:
            pass

        # Review count - look for "X sold" or "X reviews"
        review_count = None
        try:
            all_text = element.text_content()
            import re
            # Look for "X sold" pattern
            sold_match = re.search(r'(\d+)\s*sold', all_text, re.IGNORECASE)
            if sold_match:
                review_count = sold_match.group()
            else:
                # Look for review pattern
                review_match = re.search(r'(\d+)\s*(?:review|comment)', all_text, re.IGNORECASE)
                if review_match:
                    review_count = review_match.group()
        except:
            pass

        # Only return if we have at least a title
        if not title:
            logger.debug(f"Skipping product {position}: No title found")
            return None

        # Image URL - look for img tags with src or data-src attributes
        image_url = None
        try:
            img_elem = element.query_selector("img")
            if img_elem:
                # Try src first, then data-src (lazy loading)
                image_url = img_elem.get_attribute("src") or img_elem.get_attribute("data-src")
                # Ensure it's a valid URL
                if image_url and (image_url.startswith("http") or image_url.startswith("//")):
                    if image_url.startswith("//"):
                        image_url = "https:" + image_url
                else:
                    image_url = None
        except:
            pass

        product = Product(
            title=title,
            price=price or "N/A",
            rating=rating or "N/A",
            review_count=review_count or "N/A",
            url=url or "N/A",
            image_url=image_url,
        )

        return product

    except Exception as e:
        logger.warning(f"Error extracting single product at position {position}: {e}")
        return None


# ============================================================================
# Main Scraping Function
# ============================================================================
def scrape_aliexpress(search_query: str = SEARCH_QUERY) -> List[Product]:
    """
    Main scraping function that orchestrates the entire process.

    Args:
        search_query: Product to search for on AliExpress

    Returns:
        List of extracted Product objects
    """
    playwright = None
    browser = None
    context = None
    page = None
    products = []

    try:
        logger.info("=" * 70)
        logger.info(f"Starting AliExpress BULK scraper - Search: '{search_query}'")
        logger.info(f"Target: {MAX_PRODUCTS} products with {DELAY_MIN}-{DELAY_MAX}s delays")
        logger.info(f"Timestamp: {datetime.now().isoformat()}")
        logger.info("=" * 70)

        # Initialize browser
        playwright, browser, context, page = initialize_browser()

        # Navigate to AliExpress
        if not navigate_to_aliexpress(page, search_query):
            logger.error("Failed to navigate to AliExpress")
            return []

        # Extract products
        products = extract_products(page, max_products=MAX_PRODUCTS)

        # Log summary
        logger.info("=" * 70)
        logger.info(f"Scraping completed successfully")
        logger.info(f"Total products extracted: {len(products)}")
        logger.info("=" * 70)

        return products

    except Exception as e:
        logger.error(f"Critical error in scraping process: {e}", exc_info=True)
        return []

    finally:
        # Cleanup resources
        try:
            if page:
                page.close()
            if context:
                context.close()
            if browser:
                browser.close()
            if playwright:
                playwright.stop()
            logger.info("Browser resources cleaned up successfully")
        except Exception as cleanup_error:
            logger.error(f"Error during cleanup: {cleanup_error}")


# ============================================================================
# Output Functions
# ============================================================================
def print_results(products: List[Product]) -> None:
    """Print scraped products in a formatted manner."""
    if not products:
        print("\nNo products were extracted.")
        return

    try:
        print("\n" + "=" * 100)
        print(f"ALIEXPRESS BULK SCRAPING RESULTS - {len(products)} Products")
        print("=" * 100)

        for idx, product in enumerate(products, 1):
            print(f"\n[Product {idx}]")
            print(f"  Title:        {(product.title or 'N/A')[:100]}")
            print(f"  Price:        {product.price or 'N/A'}")
            print(f"  Rating:       {product.rating or 'N/A'}")
            print(f"  Reviews:      {product.review_count or 'N/A'}")
            # Only show first 80 chars of URL in console
            url_display = (product.url or 'N/A')[:80] + "..." if len(product.url or 'N/A') > 80 else (product.url or 'N/A')
            print(f"  URL:          {url_display}")

        print("\n" + "=" * 100)
    except Exception as e:
        logger.warning(f"Error printing results (Unicode issue): {e}")
        print(f"\nExtracted {len(products)} products successfully (display error due to special characters)")


def save_products_to_json(products: List[Product], filename: str = "aliexpress_products_bulk.json") -> None:
    """Save products to JSON file with structured format."""
    if not products:
        logger.warning("No products to save")
        return

    try:
        import json
        from decimal import Decimal
        
        products_data = []
        for idx, product in enumerate(products, 1):
            # Parse price to extract numeric value
            price_str = product.price.replace("MAD", "").strip() if product.price else "0"
            try:
                price_value = float(price_str.replace(",", ""))
            except ValueError:
                price_value = 0.0
            
            # Parse rating
            rating_value = float(product.rating.replace(",", ".")) if product.rating and product.rating != "N/A" else 0.0
            
            # Parse review count
            review_count = int(''.join(filter(str.isdigit, product.review_count))) if product.review_count and product.review_count != "N/A" else 0
            
            # Clean product URL - extract item ID and create clean URL
            clean_url = product.url
            if product.url and "/item/" in product.url:
                try:
                    item_id = product.url.split("/item/")[1].split("?")[0]
                    clean_url = f"https://www.aliexpress.com/item/{item_id}"
                except (IndexError, AttributeError):
                    pass
            
            product_obj = {
                "name": product.title,
                "description": f"Product from AliExpress - {product.title[:100]}",
                "price": price_value,
                "cost": round(price_value * 0.6, 2),
                "profit": round(price_value * 0.4, 2),
                "category": "Electronics",
                "source": "aliexpress",
                "source_url": clean_url,
                "source_id": f"aliexpress_{idx}",
                "image_url": product.image_url or "",
                "supplier_name": "AliExpress Seller",
                "supplier_rating": rating_value,
                "supplier_review_count": review_count,
                "trend_percentage": 22.5,
                "is_active": True,
                "is_trending": review_count > 500,
                "score": int(rating_value * 20) if rating_value > 0 else 0
            }
            products_data.append(product_obj)
        
        output = {
            "timestamp": datetime.now().isoformat(),
            "total_products": len(products_data),
            "products": products_data
        }
        
        with open(filename, "w", encoding="utf-8") as jsonfile:
            json.dump(output, jsonfile, indent=2, ensure_ascii=False)
        
        logger.info(f"✅ Products saved to {filename} - {len(products_data)} items")
        print(f"\n✅ Results saved to: {filename}")

    except Exception as e:
        logger.error(f"❌ Error saving JSON: {e}")


# ============================================================================
# Entry Point
# ============================================================================
def main():
    """Main entry point for the bulk scraper."""
    try:
        # Run the scraper
        products = scrape_aliexpress(search_query=SEARCH_QUERY)

        # Display results
        print_results(products)

        # Save to JSON with structured format
        if products:
            save_products_to_json(products)

    except KeyboardInterrupt:
        logger.info("Scraping interrupted by user")
        print("\nScraping interrupted by user")
    except Exception as e:
        logger.error(f"Unexpected error in main: {e}", exc_info=True)
        print(f"Error: {e}")


if __name__ == "__main__":
    main()
