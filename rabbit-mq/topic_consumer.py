import pika, sys

pattern = sys.argv[1] if len(sys.argv) > 1 else "#"

conn = pika.BlockingConnection(pika.ConnectionParameters("localhost"))
ch = conn.channel()
ch.exchange_declare(exchange="topic_logs", exchange_type="topic", durable=True)

q = ch.queue_declare(queue="", exclusive=True)  # server-named queue
queue_name = q.method.queue
ch.queue_bind(exchange="topic_logs", queue=queue_name, routing_key=pattern)

def on_msg(ch_, method, props, body):
    print(f"[{pattern}] got:", body.decode())
    ch_.basic_ack(method.delivery_tag)

ch.basic_consume(queue=queue_name, on_message_callback=on_msg, auto_ack=False)
print(f"Subscribed to '{pattern}'. Ctrl+C to exit")
ch.start_consuming()