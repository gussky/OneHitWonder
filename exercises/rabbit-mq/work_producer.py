import pika, time

params = pika.ConnectionParameters("localhost")
conn = pika.BlockingConnection(params)
ch = conn.channel()
ch.queue_declare(queue="tasks", durable=True)

for i in range(100):
    body = f"task-{i}"
    ch.basic_publish(
        exchange="",
        routing_key="tasks",
        body=body.encode(),
        properties=pika.BasicProperties(delivery_mode=2),
    )
    print("Enqueued:", body)
    time.sleep(0.1)
conn.close()