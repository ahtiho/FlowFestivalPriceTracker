#!/usr/bin/env python3
"""
Script to monitor ticket prices from liputon.fi and run scheduled checks.
"""

import logging
import re
from typing import Dict, Optional
from apscheduler.schedulers.blocking import BlockingScheduler
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import requests
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Constants
URL = "https://www.liputon.fi/events/101857"
CHECK_INTERVAL_MINUTES = 1
DATE_PATTERN = re.compile(r'\d{2}\.\d{2}\.\d{4}')
BOT_TOKEN = os.getenv('BOT_TOKEN')
CHAT_ID = os.getenv('CHAT_ID')
threshold_price = 230.0  # Set your desired threshold price here

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def get_dynamic_html() -> str:
    """Fetch dynamic HTML content from the ticket page."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(URL, wait_until="networkidle")
            return page.content()
        finally:
            browser.close()


def parse_price(price_text: str) -> Optional[float]:
    """Parse price from text string."""
    clean_price = price_text.replace('€', '').replace(',', '.').replace('alk.', '').strip()
    try:
        return float(clean_price)
    except ValueError:
        logger.warning(f"Could not parse price from: {clean_price}")
        return None


def extract_prices() -> Dict[str, float]:
    """Extract ticket prices from the HTML content and map to ticket types."""
    html = get_dynamic_html()
    soup = BeautifulSoup(html, 'html.parser')
    
    prices = {}
    
    # Find all ticket types and their prices
    ticket_rows = soup.select('div.row')
    for row in ticket_rows:
        title_elem = row.select_one('.col-sm-8.event-subevent-left-info.text-center')
        if not title_elem:
            continue
            
        title = title_elem.text.strip()
        value_blocks = row.select('.col-sm-4 .event-subevent-right-info.text-center')
        
        for value_elem in value_blocks:
            price_text = value_elem.text.strip()
            if '€' in price_text:
                price = parse_price(price_text)
                if price is not None:
                    # Remove date from title
                    clean_title = DATE_PATTERN.sub('', title).strip()
                    prices[clean_title] = price
                    logger.debug(f"Parsed price for {clean_title}: {price}")
    
    return prices


def check_prices() -> None:
    """Check and log current ticket prices."""
    try:
        prices = extract_prices()
        print(prices['3 PÄIVÄÄ'], prices['2 PÄIVÄÄ PE-LA'], prices['2 PÄIVÄÄ PE+SU'])
        if prices:
            # Check if any ticket is below threshold
            if (prices['3 PÄIVÄÄ'] < threshold_price or
                prices['2 PÄIVÄÄ PE-LA'] < threshold_price - 30 or
                prices['2 PÄIVÄÄ PE+SU'] < threshold_price - 30):

                print(prices['3 PÄIVÄÄ'], prices['2 PÄIVÄÄ PE-LA'], prices['2 PÄIVÄÄ PE+SU'])
                message = f"Ticket prices have dropped below the threshold:\n• 3 PÄIVÄÄ: {prices['3 PÄIVÄÄ']}€\n• 2 PÄIVÄÄ PE-LA: {prices['2 PÄIVÄÄ PE-LA']}€\n• 2 PÄIVÄÄ PE+SU: {prices['2 PÄIVÄÄ PE+SU']}€"
                print(message)
                logger.info(message)
                send_telegram_alert(message, BOT_TOKEN, CHAT_ID)
        logger.info(f"Current prices: {prices}")
    except Exception as e:
        logger.error(f"Error checking prices: {e}")

def send_telegram_alert(message, bot_token, chat_id):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"  # optional, allows *bold*, _italic_, etc.
    }
    response = requests.post(url, json=payload)
    if response.status_code != 200:
        print("Telegram error:", response.text)
    else:
        print("Telegram alert sent!")
        
def main():
    """Main function to run the script."""
    logger.info("Starting ticket price monitor")
    
    # Test run
    try:
        initial_prices = extract_prices()
        logger.info(f"Initial price check: {initial_prices}")
        
        # Set up scheduler
        scheduler = BlockingScheduler()
        scheduler.add_job(check_prices, 'interval', minutes=CHECK_INTERVAL_MINUTES)
        logger.info(f"Scheduler started. Running every {CHECK_INTERVAL_MINUTES} minute(s)...")
        
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")
    except Exception as e:
        logger.error(f"An error occurred: {e}")


if __name__ == "__main__":
    main()