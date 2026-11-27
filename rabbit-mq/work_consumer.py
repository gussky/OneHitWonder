import pika, time, os

def on_msg(ch, method, properties, body):
    print(f"[{os.getpid()}] processing:", body.decode())
    time.sleep(1)  # simulate work
    ch.basic_ack(method.delivery_tag)

params = pika.ConnectionParameters("localhost")
conn = pika.BlockingConnection(params)
ch = conn.channel()
ch.queue_declare(queue="tasks", durable=True)

# FAIR DISPATCH: don't give a worker more than 1 unacked message at a time
ch.basic_qos(prefetch_count=1)

ch.basic_consume(queue="tasks", on_message_callback=on_msg, auto_ack=False)
print("Worker ready...")
ch.start_consuming()