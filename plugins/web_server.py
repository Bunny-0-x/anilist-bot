from aiohttp import web

async def web_server():
    web_app = web.Application(client_max_size=30000000)
    
    async def hello(request):
        return web.Response(text="AniList Omni-Scraper is Online.")
        
    web_app.add_routes([web.get('/', hello)])
    return web_app
