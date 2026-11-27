import pika

conn = pika.BlockingConnection(pika.ConnectionParameters("localhost"))
ch = conn.channel()
ch.exchange_declare(exchange="topic_logs", exchange_type="topic", durable=True)

for service in ["auth", "payment"]:
    for level in ["info", "warning", "error"]:
        key = f"{service}.{level}"
        msg = f"{key} message"
        ch.basic_publish(
            exchange="topic_logs",
            routing_key=key,
            body=msg.encode(),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        print("sent:", key)
conn.close()