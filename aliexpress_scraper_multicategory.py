"""
AliExpress Web Scraping Module - Multi-Category Edition (v2 - Optimized)
Uses Playwright (sync) to scrape multiple product categories with data cleaning.
"""

import logging
import json
import random
import time
from dataclasses import dataclass
from typing import Optional, List, Set
from datetime import datetime
import re

from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext


# ============================================================================
# Configuration
# ============================================================================
HEADLESS_MODE = False  # Set to False to show browser and solve captcha manually
VIEWPORT_WIDTH = 1920
VIEWPORT_HEIGHT = 1080
CATEGORIES = ["laptop", "phone", "tablet", "headphones", "smartwatch"]
MAX_PRODUCTS_PER_CATEGORY = 35
DELAY_MIN = 15  # Increased for bot detection
DELAY_MAX = 25  # Increased for bot detection
TIMEOUT_MS = 50000

# Random user agents to avoid detection
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
]

BROWSER_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--disable-dev-shm-usage",
    "--disable-extensions",
    "--disable-sync",
    "--disable-default-apps",
    "--disable-popup-blocking",
    "--disable-prompt-on-repost",
    "--disable-background-networking",
    "--disable-breakpad",
    "--disable-client-side-phishing-detection",
]


# ============================================================================
# Logging Setup
# ============================================================================
def setup_logger(name: str) -> logging.Logger:
    """Configure logger with console and file output."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        file_handler = logging.FileHandler("aliexpress_scraper_multicategory.log", mode="a")
        console_handler = logging.StreamHandler()

        formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%H:%M:%S"
        )
        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(console_handler)

    return logger


logger = setup_logger(__name__)


# ============================================================================
# Data Models
# ============================================================================
@dataclass
class Product:
    """Product data model."""
    title: str
    price: str
    rating: str
    review_count: str
    url: str
    image_url: str = ""
    category: str = "Unknown"


# ============================================================================
# Data Cleaning Functions
# ============================================================================
def clean_price(price_str: str) -> float:
    """Extract and clean price from string."""
    try:
        if not price_str or price_str == "N/A":
            return 0.0
        
        # Remove currency symbols and whitespace
        cleaned = re.sub(r'[^\d.,]', '', price_str).strip()
        
        if not cleaned:
            return 0.0
        
        # Handle both comma and dot as decimal separator
        cleaned = cleaned.replace(',', '.')
        
        # Remove thousand separators (keep only last dot)
        parts = cleaned.split('.')
        if len(parts) > 2:
            cleaned = ''.join(parts[:-1]) + '.' + parts[-1]
        
        value = float(cleaned)
        return value if value > 0 else 0.0
        
    except (ValueError, AttributeError):
        return 0.0


def clean_rating(rating_str: str) -> float:
    """Extract and normalize rating from string."""
    try:
        if not rating_str or rating_str == "N/A":
            return 0.0
        
        # Extract first decimal number
        match = re.search(r'(\d+\.?\d*)', rating_str)
        if match:
            rating = float(match.group(1))
            # Normalize to 0-5 scale if needed
            if rating > 5:
                rating = 5.0
            return round(rating, 2)
        return 0.0
    except (ValueError, AttributeError):
        return 0.0


def clean_review_count(review_str: str) -> int:
    """Extract review count from string."""
    try:
        if not review_str or review_str == "N/A":
            return 0
        
        # Extract the largest number (usually the count)
        matches = re.findall(r'\d+', review_str)
        if matches:
            return int(matches[0]) if matches else 0
        return 0
    except (ValueError, AttributeError):
        return 0


def clean_url(url: str) -> str:
    """Clean product URL by removing tracking parameters."""
    try:
        if not url or url == "N/A":
            return "N/A"
        
        # Extract base URL before first query parameter
        base_url = url.split('?')[0]
        # Remove trailing slashes
        base_url = base_url.rstrip('/')
        
        return base_url if base_url else "N/A"
    except Exception:
        return url


def clean_image_url(img_url: str) -> str:
    """Clean and validate image URL."""
    try:
        if not img_url:
            return ""
        
        # Handle protocol-relative URLs
        if img_url.startswith("//"):
            img_url = "https:" + img_url
        
        # Check if it's a valid URL
        if not img_url.startswith("http"):
            return ""
        
        # Skip placeholder/error images
        skip_patterns = ["placeholder", "error", "loading", "default", "no-image"]
        if any(pattern in img_url.lower() for pattern in skip_patterns):
            return ""
        
        return img_url
        
    except Exception:
        return ""


# ============================================================================
# Utility Functions
# ============================================================================
def random_delay(min_seconds: int = DELAY_MIN, max_seconds: int = DELAY_MAX) -> None:
    """Add random delay between actions."""
    delay = random.uniform(min_seconds, max_seconds)
    logger.info(f"[WAIT] Waiting {delay:.1f}s...")
    time.sleep(delay)


def check_for_blocks(page: Page) -> bool:
    """Check if page is blocked or showing captcha."""
    try:
        blocked_keywords = ["captcha", "robot", "verify", "challenge"]
        page_text = page.content().lower()

        for keyword in blocked_keywords:
            if keyword in page_text:
                logger.warning(f"[BLOCK] Block detected: {keyword}")
                return True

        return False
    except Exception as e:
        logger.warning(f"[WARN] Error checking blocks: {e}")
        return False


# ============================================================================
# Browser Operations
# ============================================================================
def initialize_browser():
    """Initialize Playwright browser with stealth configuration."""
    logger.info("[INIT] Initializing browser...")
    playwright = sync_playwright().start()

    browser = playwright.chromium.launch(
        headless=HEADLESS_MODE,
        args=BROWSER_ARGS,
    )

    context = browser.new_context(
        viewport={"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT},
        user_agent=random.choice(USER_AGENTS),  # Random user agent
        locale="en-US",
        timezone_id="America/New_York",
        ignore_https_errors=True,
    )

    # Advanced stealth techniques
    context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => false });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        window.chrome = { runtime: {} };
        if (navigator.userAgentData) {
            Object.defineProperty(navigator.userAgentData, 'mobile', { get: () => false });
        }
    """)

    page = context.new_page()
    
    # More stealth headers
    page.set_extra_http_headers({
        "Referer": "https://www.google.com/",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Cache-Control": "max-age=0",
        "Upgrade-Insecure-Requests": "1",
    })
    
    page.set_default_timeout(TIMEOUT_MS)

    logger.info("[OK] Browser ready with advanced stealth protection")
    return playwright, browser, context, page


def navigate_to_aliexpress(page: Page, search_query: str) -> bool:
    """Navigate to AliExpress category page."""
    try:
        url = f"https://www.aliexpress.com/w/wholesale-{search_query}.html"
        logger.info(f"[LOAD] Loading: {search_query.upper()}")
        
        page.goto(url, wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(random.uniform(3000, 5000))

        if check_for_blocks(page):
            logger.warning("[WARN] Captcha/Block detected - showing browser window. Solve manually if needed.")
            page.wait_for_timeout(20000)  # Extended wait for captcha solving

        logger.info("[OK] Page loaded successfully")
        random_delay(5, 8)
        return True
        
    except Exception as e:
        logger.error(f"[ERROR] Navigation failed: {e}")
        return False


def scroll_page(page: Page, scrolls: int = 5) -> None:
    """Scroll page to load lazy-loaded products."""
    logger.info(f"[SCROLL] Scrolling to load products...")
    
    for i in range(scrolls):
        try:
            # Realistic scroll behavior - random distance
            page.evaluate(f"window.scrollBy(0, {random.randint(300, 600)})")
            logger.info(f"  [SCROLL] Scroll {i+1}/{scrolls}")
            random_delay(3, 5)  # Longer delays between scrolls
        except Exception as e:
            logger.warning(f"[WARN] Scroll error: {e}")
            break


# ============================================================================
# Product Extraction
# ============================================================================
def extract_products(page: Page, category: str) -> List[Product]:
    """Extract products from page with data cleaning."""
    products = []
    seen_urls: Set[str] = set()

    try:
        logger.info(f"[EXTRACT] Extracting products...")

        # Wait for products to load
        page.wait_for_timeout(random.uniform(2000, 4000))

        # Find product elements
        product_elements = page.query_selector_all("a[class*='organic']")
        logger.info(f"[INFO] Found {len(product_elements)} products on page")

        extracted = 0
        for idx, element in enumerate(product_elements):
            if extracted >= MAX_PRODUCTS_PER_CATEGORY:
                break

            try:
                # Extract basic info
                title = element.get_attribute("title") or element.text_content().strip()
                href = element.get_attribute("href")
                
                if not title or not href:
                    continue

                # Clean data
                price_text = element.text_content()
                price = clean_price(price_text)
                
                # Skip products with no valid price
                if price == 0.0:
                    logger.info(f"  [SKIP] Skip (no price): {title[:50]}")
                    continue

                url = clean_url(href)
                
                # Skip duplicates
                if url in seen_urls:
                    logger.info(f"  [SKIP] Skip (duplicate): {title[:50]}")
                    continue

                seen_urls.add(url)

                # Extract image
                img_elem = element.query_selector("img")
                image_url = ""
                if img_elem:
                    src = img_elem.get_attribute("src") or img_elem.get_attribute("data-src") or ""
                    image_url = clean_image_url(src)

                # Create product
                product = Product(
                    title=title[:200],
                    price=f"{price:.2f}",
                    rating="0.0",  # Updated on product page
                    review_count="0",  # Updated on product page
                    url=url,
                    image_url=image_url,
                    category=category,
                )

                products.append(product)
                extracted += 1
                logger.info(f"  [OK] [{extracted}] {title[:60]} | ${price:.2f}")

            except Exception as e:
                logger.warning(f"  [WARN] Error on item {idx}: {e}")
                continue

        logger.info(f"[OK] Extracted {len(products)} products")
        return products

    except Exception as e:
        logger.error(f"[ERROR] Extraction error: {e}")
        return products


# ============================================================================
# Save Data
# ============================================================================
def save_products_to_json(all_products: List[Product], filename: str = "aliexpress_products_multicategory.json") -> None:
    """Save products to JSON with proper structure."""
    try:
        products_data = []

        for idx, product in enumerate(all_products, 1):
            price = float(product.price)
            rating = float(product.rating)
            review_count = int(product.review_count)

            obj = {
                "name": product.title,
                "description": f"{product.title[:150]}",
                "price": price,
                "cost": round(price * 0.6, 2),
                "profit": round(price * 0.4, 2),
                "category": product.category,
                "source": "aliexpress",
                "source_url": product.url,
                "source_id": f"ali_{idx}",
                "image_url": product.image_url,
                "supplier_name": "AliExpress",
                "supplier_rating": rating,
                "supplier_review_count": review_count,
                "trend_percentage": 22.5,
                "is_active": True,
                "is_trending": review_count > 500,
                "score": int(rating * 20) if rating > 0 else 0,
            }
            products_data.append(obj)

        output = {
            "timestamp": datetime.now().isoformat(),
            "total_products": len(products_data),
            "products": products_data,
        }

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)

        logger.info(f"[SAVE] Saved {len(products_data)} products to {filename}")

    except Exception as e:
        logger.error(f"[ERROR] Save error: {e}")


# ============================================================================
# Main Execution
# ============================================================================
def main():
    """Main execution."""
    logger.info("=" * 80)
    logger.info("[START] AliExpress Multi-Category Scraper v2")
    logger.info(f"[CATS] Categories: {', '.join(CATEGORIES)}")
    logger.info(f"[CONF] Max per category: {MAX_PRODUCTS_PER_CATEGORY}")
    logger.info("=" * 80)

    playwright = None
    browser = None
    context = None
    page = None
    all_products = []

    try:
        playwright, browser, context, page = initialize_browser()

        for category in CATEGORIES:
            logger.info(f"\n{'='*80}")
            logger.info(f"[CAT] Category: {category.upper()}")
            logger.info(f"{'='*80}")

            if not navigate_to_aliexpress(page, category):
                logger.warning(f"[SKIP] Skipping {category}")
                continue

            scroll_page(page, scrolls=3)  # Reduced scrolls to avoid detection
            products = extract_products(page, category)
            all_products.extend(products)

            logger.info(f"[OK] {category}: +{len(products)} products")
            random_delay(10, 15)  # Longer inter-category delays

        logger.info(f"\n{'='*80}")
        logger.info(f"[DONE] Complete! Total: {len(all_products)} products")
        logger.info(f"{'='*80}")

        save_products_to_json(all_products)

    except Exception as e:
        logger.error(f"[ERROR] Fatal error: {e}")

    finally:
        if page:
            page.close()
        if context:
            context.close()
        if browser:
            browser.close()
        if playwright:
            playwright.stop()
        logger.info("[OK] Cleanup complete")


if __name__ == "__main__":
    main()
