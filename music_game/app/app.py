import connexion

app = connexion.FlaskApp(__name__, specification_dir=".")
app.add_api("openapi.yaml")

if (__name__ == "__main__"):
    app.run(host="0.0.0.0", port=5000)