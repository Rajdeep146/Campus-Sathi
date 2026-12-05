from flask import Blueprint

main = Blueprint("main", __name__)

@main.route("/")
def home():
    return "Campus Connect is running!"