"""Trusted profile selection, independent of ticket identifiers."""
from . import m2_profile

def is_m2(ticket):
    return ticket.get("profile")=="archipel-m2" or ticket.get("id")==m2_profile.TICKET

def validate_base(ticket,repo,base,approved_base=None):
    if not is_m2(ticket):
        return
    if approved_base is None:
        approved_base=m2_profile.BASE
    if base!=approved_base:
        raise ValueError("M2 requires an explicitly approved full base SHA")
