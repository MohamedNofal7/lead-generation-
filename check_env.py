from dotenv import load_dotenv
import os

load_dotenv()

key = os.getenv('APOLLO_API_KEY')
if key:
    print(f'Key found! First 10 chars: {key[:10]}...')
    print(f'Key length: {len(key)}')
else:
    print('ERROR: Apollo key not found in .env file!')
