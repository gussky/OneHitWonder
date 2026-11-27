import pika, time

conn = pika.BlockingConnection(pika.ConnectionParameters("localhost"))
ch = conn.channel()
ch.exchange_declare(exchange="logs", exchange_type="fanout", durable=True)

for i in range(50):
    msg = f"log event {i}"
    ch.basic_publish(
        exchange="logs",
        routing_key="",
        body=msg.encode(),
        properties=pika.BasicProperties(delivery_mode=2),
    )
    print("published:", msg)
conn.close()