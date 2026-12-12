from app import create_app

app = create_app()
app.config["TEMPLATES_AUTO_RELOAD"] = True

if __name__ == "__main__":
    app.run(debug=True, use_reloader=False, threaded=True, host="127.0.0.1", port=5000)
