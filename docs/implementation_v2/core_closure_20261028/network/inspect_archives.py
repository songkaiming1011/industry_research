from pathlib import Path
from bs4 import BeautifulSoup

for file in sorted((Path(__file__).parent / 'raw').glob('*.html')):
    soup = BeautifulSoup(file.read_bytes(), 'html.parser')
    print('\nFILE', file.name)
    print('META', [(m.get('name'), m.get('content')) for m in soup.select('meta') if any(k in str(m).lower() for k in ('date', 'title'))])
    print('CONTAINERS', [(t.name, t.get('id'), t.get('class'), len(t.get_text())) for t in soup.find_all(['div', 'article', 'td']) if t.get('id') or (t.get('class') and len(t.get_text()) > 500)][:40])
    print('DOWNLOADS', [(a.get_text(strip=True), a.get('href'), a.get('onclick')) for a in soup.select('a') if any(k in str(a) for k in ('下载', '.pdf', '.doc', '预览'))][:15])
    print('END', soup.get_text(' ', strip=True)[-300:])
