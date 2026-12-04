"""Inert example source for the route inventory walkthrough."""

from django.urls import path
from flask import Flask

app = Flask(__name__)


def status(request):
    return None


urlpatterns = [path("status/", status)]


@app.get("/about")
def about():
    return "Example"
