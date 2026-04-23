# queue.py
import redis
from rq import Queue

redis_conn = redis.Redis(host='localhost', port=6379)
q = Queue("listing_queue", connection=redis_conn)