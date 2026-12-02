import pika

conn = pika.BlockingConnection(pika.ConnectionParameters("localhost"))
ch = conn.channel()
ch.exchange_declare(exchange="direct_logs", exchange_type="direct", durable=True)

for level in ["info", "warning", "error"]:
    msg = f"{level} message"
    ch.basic_publish(
        exchange="direct_logs",
        routing_key=level,
        body=msg.encode(),
        properties=pika.BasicProperties(delivery_mode=2),
    )
    print("sent:", msg)
conn.close()