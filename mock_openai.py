import json
from http.server import BaseHTTPRequestHandler, HTTPServer

class MockOpenAI(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass # Silent
        
    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        
        if not hasattr(MockOpenAI, 'step'):
            MockOpenAI.step = 0
            
        cmds = [
            'get_alerts()',
            'search_logs("api-gateway", "")',
            'search_logs("user-service", "5433")',
            'check_config("user-service")',
            'diagnose()'
        ]
        
        cmd = cmds[min(MockOpenAI.step, len(cmds)-1)]
        MockOpenAI.step += 1
        
        resp = {
            "choices": [
                {
                    "message": {
                        "content": f"I will now run the command:\n{cmd}\n"
                    }
                }
            ]
        }
        
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(resp).encode('utf-8'))

if __name__ == '__main__':
    server = HTTPServer(('localhost', 11434), MockOpenAI)
    print("Mock OpenAI running on port 11434...")
    server.serve_forever()
