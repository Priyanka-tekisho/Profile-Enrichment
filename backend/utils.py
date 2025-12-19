from urllib.parse import urlparse

def extract_domain(website=None, email=None):
    if website:
        url = website if website.startswith("http") else "https://" + website
        parsed = urlparse(url)
        return parsed.netloc.replace("www.", "")
    if email and "@" in email:
        return email.split("@")[1]
    return None
