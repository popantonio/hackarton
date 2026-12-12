"""Exercise the organizer and fan pages with Chromium, the choice model and captured email."""

import sqlite3
from contextlib import closing
from datetime import timedelta
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from .services import DEADLINE, ROOT, seed_verified, services


def upload_samples(page, workspace):
    page.goto(workspace)
    samples = ROOT / "fan_data/samples"
    page.get_by_label("Comments or livestream chat CSVs").set_input_files(
        [samples / "comments.csv", samples / "livestream_chat.csv"]
    )
    page.get_by_role("button", name="Upload CSV").click()
    expect(page.get_by_text("20 accepted · 0 skipped")).to_be_visible()
    page.get_by_role("link", name="Open scenario").click()


def review_offer(page, concept):
    page.get_by_label("Event concept").fill(concept)
    page.get_by_label("Ticket price (EUR)").fill("48")
    page.get_by_role("button", name="Run scenario").click()
    refresh = page.get_by_role("link", name="Check run status")
    until = monotonic() + 15
    while refresh.is_visible() and monotonic() < until:
        refresh.click()
    page.get_by_role("link", name="Review simulated report").click()
    expect(page.get_by_text("2000 of 2000 simulated responses across 5 segments.")).to_be_visible()
    for name, count in {"lineup": 600, "value": 400, "access": 400, "experience": 400, "general": 200}.items():
        section = page.locator("section").filter(has=page.get_by_role("heading", name=name, exact=True))
        expect(section.get_by_text(f"{count} of {count} simulated responses")).to_be_visible()
    expect(page.get_by_role("heading", name=concept)).to_be_visible()


def play_prediction(page):
    page.get_by_text("At asking price", exact=True).click()
    expect(page.locator(".bar-series").last).to_be_visible()
    expect(page.locator(".bar-series").first).to_be_hidden()
    game = page.locator(".guess")
    for action in ("Next round", "Next round", "Play again"):
        game.get_by_role("slider").fill("35")
        game.get_by_role("button", name="Reveal result").click()
        expect(game.get_by_role("slider")).to_be_disabled()
        expect(game.locator(".verdict")).to_contain_text("met the price")
        game.get_by_role("button", name=action).click()
    expect(game.locator("[data-score]")).to_have_text("0 pts")
    expect(game.locator("[data-round]")).to_have_text("Round 1 / 3")


def publish_offer(page, workspace, concept):
    page.goto(f"{workspace}/scenario")
    review_offer(page, concept)
    play_prediction(page)
    page.get_by_role("button", name="Approve as private draft").click()
    expect(page.get_by_text("Private draft", exact=True)).to_be_visible()
    public_link = page.get_by_role("link", name="Open public campaign")
    expect(public_link).to_have_count(0)
    page.get_by_role("button", name="Publish campaign").click()
    public_link.click()
    expect(page.get_by_role("heading", name=concept)).to_be_visible()
    expect(page.get_by_text("€48.00", exact=True)).to_be_visible()
    expect(page.get_by_text("No payment needed.")).to_be_visible()
    return page.url


def check_count(page, count):
    progress = page.get_by_role("progressbar")
    expect(progress).to_have_attribute("aria-valuemax", "120")
    expect(progress).to_have_attribute("aria-valuenow", str(count))


def reserve(page, campaign, email):
    page.goto(campaign)
    page.get_by_label("Email address").fill(email)
    page.get_by_role("button", name="Reserve for free").click()
    expect(page.get_by_role("status")).to_contain_text("Check your inbox")


def open_email(page, email):
    page.get_by_role("link", name="Dev inbox").click()
    message = page.get_by_role("listitem").filter(has=page.get_by_text(email, exact=True))
    message.get_by_role("link", name="Open confirmation link").click()
    expect(page.get_by_role("heading", name="Confirm your reservation")).to_be_visible()


def count_one_fan(page, campaign):
    email = "fan@example.test"
    reserve(page, campaign, email)
    open_email(page, email)
    link = page.url
    page.goto(campaign)
    check_count(page, 119)
    page.goto(link)
    page.get_by_role("button", name="Confirm my reservation").click()
    page.get_by_role("link", name="See the campaign").click()
    check_count(page, 120)
    duplicate = "FAN+encore@example.test"
    reserve(page, campaign, duplicate)
    page.get_by_role("link", name="Dev inbox").click()
    expect(page.get_by_text(email, exact=True)).to_be_visible()
    expect(page.get_by_text(duplicate, exact=True)).to_have_count(0)
    page.goto(link)
    page.get_by_role("button", name="Confirm my reservation").click()
    expect(page.get_by_role("heading", name="Your reservation was already confirmed.")).to_be_visible()
    page.get_by_role("link", name="See the campaign").click()
    check_count(page, 120)


def check_outcome(page, campaign, count, text):
    page.goto(campaign)
    check_count(page, count)
    expect(page.get_by_role("status")).to_contain_text(text)
    expect(page.get_by_role("button", name="Reserve for free")).to_have_count(0)
    page.reload()
    check_count(page, count)
    expect(page.get_by_role("status")).to_contain_text(text)


def organizer_page(browser, workspace, name, accounts):
    return browser.new_page(locale="en-US", timezone_id="UTC", http_credentials={
        "origin": workspace, "username": name, "password": accounts[name]["password"],
    })


def check_second_workspace(browser, workspace, accounts, database):
    page = organizer_page(browser, workspace, "winter", accounts)
    page.goto(f"{workspace}/campaign")
    expect(page.get_by_text("No campaign yet")).to_be_visible()
    page.goto(f"{workspace}/report")
    expect(page.get_by_role("heading", name="Open Air Sessions")).to_be_visible()
    page.get_by_role("button", name="Approve as private draft").click()
    expect(page.get_by_text("Private draft", exact=True)).to_be_visible()
    with closing(sqlite3.connect(database)) as db:
        rows = db.execute("SELECT workspace_id, status FROM campaigns ORDER BY workspace_id").fetchall()
    assert rows == [("summer", "published"), ("summer", "published"), ("winter", "draft")], rows
    page.close()


def run_demo():
    with services() as (workspace, clock, database, accounts), sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        organizer = organizer_page(browser, workspace, "summer", accounts)
        upload_samples(organizer, workspace)
        full = publish_offer(organizer, workspace, "Summer Sessions")
        short = publish_offer(organizer, workspace, "Autumn Sessions")
        check_second_workspace(browser, workspace, accounts, database)
        page = browser.new_page(locale="en-US", timezone_id="UTC")
        for campaign in (full, short):
            seed_verified(database, urlsplit(campaign).path.rsplit("/", 1)[1], 119)
        clock.now = DEADLINE - timedelta(minutes=1)
        count_one_fan(page, full)
        page.goto(short)
        check_count(page, 119)
        reserve(page, short, "late@example.test")
        open_email(page, "late@example.test")
        clock.now = DEADLINE
        page.get_by_role("button", name="Confirm my reservation").click()
        expect(page.get_by_role("alert")).to_contain_text("closed before this reservation was confirmed")
        check_outcome(page, full, 120, "It's happening!")
        check_outcome(page, short, 119, "This event won't go ahead")
        browser.close()


if __name__ == "__main__":
    run_demo()
    print("20 accepted rows, 2,000 simulated responses, 5 segments. Duplicate counted once.")
    print("At the deadline: 120/120 confirmed, 119/120 unsuccessful. Late verification rejected.")
