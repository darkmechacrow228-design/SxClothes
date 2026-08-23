from aiogram.fsm.state import State, StatesGroup


class OnboardingFSM(StatesGroup):
    language = State()
    quiz = State()
    profile_height = State()
    profile_build = State()
    profile_presentation = State()


class WardrobeFSM(StatesGroup):
    add_text = State()
    add_photo = State()
    edit_item = State()
    search = State()


class OutfitFSM(StatesGroup):
    context = State()
    modify = State()


class WeatherFSM(StatesGroup):
    location = State()


class PremiumFSM(StatesGroup):
    promo_code = State()


class SupportFSM(StatesGroup):
    message = State()


class AdminFSM(StatesGroup):
    user_lookup = State()
    grant = State()
    block = State()
    unblock = State()
    promo = State()
    broadcast = State()
