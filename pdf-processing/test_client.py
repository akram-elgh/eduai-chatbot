import requests

URL = 'http://localhost:8000/ocr/process'
files = {'file': open('sample.pdf', 'rb')}
data = {'output': 'pdf'}

res = requests.post(URL, files=files, data=data)
if res.status_code == 200:
    with open('out.pdf', 'wb') as f:
        f.write(res.content)
    print('Saved out.pdf')
else:
    print('Error', res.status_code, res.text)
