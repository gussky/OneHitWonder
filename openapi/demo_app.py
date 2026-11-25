import connexion
app = connexion.FlaskApp(__name__, specification_dir='.')
app.add_api('demo_openapi.yaml')

if __name__ == '__main__':
    app.run(port=8080)