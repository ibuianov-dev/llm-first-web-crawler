import requests

def main():
    url = "https://books.toscrape.com/"
    response = requests.get(url)
    response.raise_for_status()

    print(response.text)