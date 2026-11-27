import pika

conn = pika.BlockingConnection(pika.ConnectionParameters("localhost"))
ch = conn.channel()

ch.exchange_declare(exchange="logs", exchange_type="fanout", durable=True)

# create a unique, auto-delete queue and bind it
q = ch.queue_declare(queue="", exclusive=True)  # server-named queue
queue_name = q.method.queue
ch.queue_bind(exchange="logs", queue=queue_name)

def on_msg(ch_, method, props, body):
    print("fanout received:", body.decode())
    ch_.basic_ack(method.delivery_tag)

ch.basic_consume(queue=queue_name, on_message_callback=on_msg, auto_ack=False)
print("Subscribed. Ctrl+C to exit")
ch.start_consuming()