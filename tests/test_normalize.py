import pytest

from radar.normalize import find_cities, is_remote, norm_company, norm_title
from radar.text import html_to_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bangalore, Karnataka, India", ["bengaluru"]),
        ("Bengaluru / Hyderabad", ["bengaluru", "hyderabad"]),
        ("Navi Mumbai", ["mumbai"]),
        ("Gurgaon or Noida", ["gurugram", "noida"]),
        ("Remote", []),
        ("", []),
    ],
)
def test_find_cities(text, expected):
    assert find_cities(text) == expected


def test_is_remote():
    assert is_remote("Remote - India")
    assert is_remote("Work from home")
    assert not is_remote("Bengaluru")


def test_norm_company():
    assert norm_company("Razorpay Software Pvt. Ltd.") == "razorpay"
    assert norm_company("Zoho Corporation") == "zoho"
    assert norm_company("Tata Consultancy Services") == "tata consultancy"


def test_norm_title():
    assert norm_title("Software Engineer (Req #1234) [Remote]") == "software engineer"


def test_html_to_text_handles_escaped_html():
    assert html_to_text("&lt;p&gt;Hi &amp;amp; bye&lt;/p&gt;") == "Hi & bye"
    assert html_to_text("<ul><li>A</li><li>B</li></ul>") == "- A\n\n- B"
    assert html_to_text(None) == ""
