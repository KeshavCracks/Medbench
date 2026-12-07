"""Local test-only relay adapter: simulated tunnel, never a real HTTPS service."""
import requests
from model_bridge import create_relay
class LocalSimulation:
    def __init__(self):self.session=requests.Session();self.session.trust_env=False
    def get(self,url,**kw):return self.session.get(url.replace('https://fixture.trycloudflare.com','http://127.0.0.1:9497'),**kw)
    def post(self,url,**kw):return self.session.post(url.replace('https://fixture.trycloudflare.com','http://127.0.0.1:9497'),**kw)
    def delete(self,url,**kw):return self.session.delete(url.replace('https://fixture.trycloudflare.com','http://127.0.0.1:9497'),**kw)
app=create_relay('B'*48,'A'*48,'https://fixture.trycloudflare.com',LocalSimulation())
