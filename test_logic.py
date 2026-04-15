import asyncio
import aiohttp
from firm_scraper_base import extract_firm_details

async def test():
    urls = [
        "https://cpadirectory.com/accounting-firms/california/los-angeles-ca/bernard-melamed/104727",
        "https://cpadirectory.com/accounting-firms/texas/san-antonio-tx/adam-dickreiter-cpa-pllc/132095"
    ]
    sem = asyncio.Semaphore(5)
    async with aiohttp.ClientSession() as session:
        for url in urls:
            print(f"\nTesting: {url}")
            res = await extract_firm_details(session, url, sem)
            if res:
                print(f"Firm: {res['firm']['Firm Name']}")
                print(f"Accountants Found: {res['firm']['Accountant Count']}")
                for acc in res['accountants']:
                    print(f"  - {acc['CPA Name']}")
            else:
                print("Failed to fetch.")

if __name__ == "__main__":
    asyncio.run(test())
