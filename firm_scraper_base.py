"""
firm_scraper_base.py — Shared async engine for CPA Firm scraper instances.
Handles firm directory pages, firm profiles, and mapping associated CPAs.
"""
import aiohttp
import asyncio
from bs4 import BeautifulSoup
import urllib.parse
import csv
import random
import os
import json
import glob
import subprocess
import time
import re

BASE_URL = "https://cpadirectory.com"
MAX_ROWS_PER_FILE = 50000
CONCURRENT_LIMIT = 10          
NORDVPN_PATH = r"C:\Program Files\NordVPN\NordVPN.exe"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:120.0) Gecko/20100101 Firefox/120.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/120.0.0.0 Safari/537.36",
]

_vpn_lock = None

def _get_vpn_lock():
    global _vpn_lock
    if _vpn_lock is None:
        _vpn_lock = asyncio.Lock()
    return _vpn_lock

def _reconnect_nordvpn_sync():
    print("[VPN] Disconnecting NordVPN...", flush=True)
    try:
        subprocess.run([NORDVPN_PATH, "-d"], timeout=20, capture_output=True)
    except Exception as e:
        print(f"[VPN] Disconnect error: {e}", flush=True)
    time.sleep(3)
    print("[VPN] Connecting NordVPN...", flush=True)
    try:
        subprocess.run([NORDVPN_PATH, "-c"], timeout=30, capture_output=True)
    except Exception as e:
        print(f"[VPN] Connect error: {e}", flush=True)
    time.sleep(8)

async def reconnect_nordvpn():
    lock = _get_vpn_lock()
    async with lock:
        await asyncio.to_thread(_reconnect_nordvpn_sync)

class DualCsvManager:
    def __init__(self, firm_filename, cpa_filename):
        self.firm_filename = firm_filename
        self.cpa_filename = cpa_filename
        self.firm_fields = ['Firm Name', 'Phone', 'Address', 'Website', 'Profile URL', 'Accountant Count']
        self.cpa_fields = ['CPA Name', 'CPA Profile URL', 'CPA Phone', 'Firm Name', 'Firm URL']
        
        mode = 'a' if os.path.exists(firm_filename) else 'w'
        self.firm_file = open(firm_filename, mode=mode, newline='', encoding='utf-8')
        self.cpa_file = open(cpa_filename, mode=mode, newline='', encoding='utf-8')
        
        self.firm_writer = csv.DictWriter(self.firm_file, fieldnames=self.firm_fields)
        self.cpa_writer = csv.DictWriter(self.cpa_file, fieldnames=self.cpa_fields)
        
        if mode == 'w':
            self.firm_writer.writeheader()
            self.cpa_writer.writeheader()

    def write_firm(self, row):
        self.firm_writer.writerow(row)
        self.firm_file.flush()

    def write_cpa(self, row):
        self.cpa_writer.writerow(row)
        self.cpa_file.flush()

    def close(self):
        self.firm_file.close()
        self.cpa_file.close()

async def make_request(session, url, semaphore):
    async with semaphore:
        for attempt in range(3):
            try:
                headers = {"User-Agent": random.choice(USER_AGENTS)}
                async with session.get(url, headers=headers, timeout=20) as resp:
                    if resp.status == 200: return await resp.read()
                    if resp.status in [403, 429]:
                        await reconnect_nordvpn()
            except: pass
            await asyncio.sleep(1)
        return None

async def extract_firm_details(session, url, semaphore):
    try:
        content = await make_request(session, url, semaphore)
        if not content: return None
        soup = BeautifulSoup(content, 'lxml')
        
        # Name
        name = ""
        h1 = soup.find('h1')
        if h1: name = h1.get_text(strip=True)
        if not name:
            h3_about = soup.find('h3', string=re.compile(r'About', re.I))
            if h3_about: name = h3_about.get_text(strip=True).replace("About ", "").replace("About", "").strip()
        if not name and soup.title:
            name = soup.title.string.split(',')[0].strip()

        # Phone
        phone = ""
        tel = soup.select_one('a[href^="tel:"]')
        if tel: phone = tel.get('href').replace('tel:', '')

        # Website
        website = "Not provided"
        site_link = soup.find('a', string=re.compile(r'Visit Website', re.I))
        if site_link:
            href = site_link.get('href', '')
            if href and 'cpadirectory.com' not in href:
                website = href.split('?')[0]

        # Address (Google Maps is best)
        address = ""
        maps = soup.find('a', href=re.compile(r'google.com/maps/place/'))
        if maps:
            address = urllib.parse.unquote(maps.get('href').split('place/')[-1]).replace('+', ' ')
        
        # Accountants Mapping (Scoped specifically to the Firm's members section)
        accountants = []
        acc_header = soup.find('h3', string=re.compile(r'Accountants at this Firm', re.I))
        if acc_header:
            # Check for "no accountants listed" message
            container = acc_header.find_parent('div', class_='col-md-8') or acc_header.parent
            section_text = container.get_text() if container else ""
            
            if "no accountants listed" not in section_text.lower():
                # Extract only from .listing-block elements within this section's context
                # We search forward from the header until the next main section
                curr = acc_header.next_sibling
                while curr:
                    if curr.name in ['h3', 'h4']: break # New section starts
                    if hasattr(curr, 'select'):
                        for block in curr.select('.listing-block'):
                            a = block.select_one('a[href*="/certified-public-accountants/"]')
                            if a:
                                acc_name = a.get_text(strip=True)
                                acc_url = a.get('href')
                                if not acc_url.startswith('http'): acc_url = BASE_URL + acc_url
                                
                                acc_phone = ""
                                pbtn = block.select_one('.show-number')
                                if pbtn: acc_phone = pbtn.get_text(strip=True)
                                
                                accountants.append({
                                    'CPA Name': acc_name,
                                    'CPA Profile URL': acc_url,
                                    'CPA Phone': acc_phone,
                                    'Firm Name': name,
                                    'Firm URL': url
                                })
                    curr = curr.next_sibling

        return {
            'firm': {
                'Firm Name': name, 'Phone': phone, 'Address': address, 
                'Website': website, 'Profile URL': url, 'Accountant Count': len(accountants)
            },
            'accountants': accountants
        }
    except Exception as e:
        print(f"[Error] {url}: {e}")
        return None

async def get_firm_urls(session, page, semaphore):
    url = f"{BASE_URL}/accounting-firms?page={page}"
    try:
        content = await make_request(session, url, semaphore)
        if not content: return []
        soup = BeautifulSoup(content, 'lxml')
        return [a.get('href') if a.get('href').startswith('http') else BASE_URL + a.get('href') 
                for a in soup.select("a.btn-primary[href*='/accounting-firms/']") if a.get('href')]
    except: return []

async def run_instance(start_page, end_page, instance_id):
    state_file = f"state_firm_{instance_id}.json"
    pg = max(start_page, json.load(open(state_file)).get('page', 1) if os.path.exists(state_file) else 1)
    db = DualCsvManager(f"firms_{instance_id}.csv", f"mapped_cpas_{instance_id}.csv")
    sem = asyncio.Semaphore(CONCURRENT_LIMIT)
    async with aiohttp.ClientSession() as session:
        while pg <= end_page:
            urls = await get_firm_urls(session, pg, sem)
            if not urls: break
            results = await asyncio.gather(*[extract_firm_details(session, u, sem) for u in urls])
            for res in results:
                if res:
                    db.write_firm(res['firm'])
                    for acc in res['accountants']: db.write_cpa(acc)
            with open(state_file, 'w') as f: json.dump({'page': pg}, f)
            pg += 1
    db.close()
