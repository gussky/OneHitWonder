import pika
params = pika.ConnectionParameters(host="localhost", port=5672)
conn = pika.BlockingConnection(params)
ch = conn.channel()

# durable queue (survives broker restart)
ch.queue_declare(queue="hello", durable=True)
# persistent message (delivery_mode=2)

ch.basic_publish(
    exchange="",
    routing_key="hello",
    body=b"Hello Rabbit!",
    properties=pika.BasicProperties(delivery_mode=2),
)
print("Sent: Hello Rabbit!")
conn.close()