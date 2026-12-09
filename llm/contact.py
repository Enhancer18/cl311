
"""Contact collection: lets residents optionally provide details for follow-up."""

import re

PHONE = re.compile(r"^\+?[\d\s().-]{7,20}$")
EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")


def validate_contact(contact):
    """Checks whether the optional contact details are valid."""

    phone = contact.get("phone", "")
    email = contact.get("email", "")

    if phone and not PHONE.fullmatch(phone):
        return False

    if email and not EMAIL.fullmatch(email):
        return False

    return True


def collect_contact():
    """Asks the resident whether they want to provide contact details."""

    # Ask for consent.
    while True:
        answer = input(
            "Would you like to provide contact information "
            "for follow-up? (yes/no): "
        ).strip().lower()

        if answer in ("yes", "y"):
            break
        elif answer in ("no", "n"):
            return None
        else:
            print("Please enter yes or no.")

    # Collect and validate contact information.
    contact = {
        "name": "",
        "phone": "",
        "email": ""
    }

    while True:
        # Only ask for fields that are still empty.
        if not contact["name"]:
            contact["name"] = input("Name (optional): ").strip()

        if not contact["phone"]:
            contact["phone"] = input("Phone number (optional): ").strip()

        if not contact["email"]:
            contact["email"] = input("Email address (optional): ").strip()

        # Require a phone number or email.
        if not contact["phone"] and not contact["email"]:
            print("Please provide at least a phone number or email address.")
        elif not validate_contact(contact):
            print("Invalid phone number or email.")

            if contact["phone"] and not PHONE.fullmatch(contact["phone"]):
                contact["phone"] = ""

            if contact["email"] and not EMAIL.fullmatch(contact["email"]):
                contact["email"] = ""
        else:
            return {
                "consent": True,
                **contact
            }

        # Ask whether they want to retry or clear their information.
        while True:
            choice = input(
                "Would you like to retry or clear your contact information? "
                "(retry/clear): "
            ).strip().lower()

            if choice in ("retry", "r"):
                break
            elif choice in ("clear", "c"):
                return None
            else:
                print("Please enter retry or clear.")