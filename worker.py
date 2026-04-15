import sys
import asyncio
from firm_scraper_base import run_instance

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python worker.py <start_page> <end_page> <instance_id>")
        sys.exit(1)
        
    start = int(sys.argv[1])
    end = int(sys.argv[2])
    idx = int(sys.argv[3])
    
    asyncio.run(run_instance(start, end, idx))
