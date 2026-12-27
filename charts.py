
import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

def chart_city_bar(tickets):
    closed = tickets.dropna(subset=["resolution_hours"])
    cities = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]

    means = [
        closed.loc[
            closed["city"] == city, "resolution_hours"
        ].mean()
        for city in cities
    ]

    fig, ax = plt.subplots()
    ax.bar(cities, means)
    ax.set_title("1. Average Resolution Hours by City")
    ax.set_ylabel("Mean resolution hours")
    ax.set_ylim(bottom=0)
    return fig


def chart_resolution_hist(tickets):
    closed = tickets.dropna(subset=["resolution_hours"])

    fig, ax = plt.subplots()
    ax.hist(closed["resolution_hours"], bins=30)
    ax.set_title("2. Distribution of Resolution Hours")
    ax.set_xlabel("Resolution hours")
    ax.set_ylabel("Number of tickets")
    return fig


def chart_corr_heatmap(features):
    corr = features.select_dtypes(
        include="number"
    ).corr()

    fig, ax = plt.subplots()
    image = ax.imshow(corr, cmap="coolwarm", vmin=-1, vmax=1)

    ax.set_xticks(range(len(corr.columns)))
    ax.set_yticks(range(len(corr.columns)))
    ax.set_xticklabels(corr.columns, rotation=90)
    ax.set_yticklabels(corr.columns)
    ax.set_title("3. Feature Correlation Heatmap")

    fig.colorbar(image, ax=ax)
    return fig
