"""
study.py — StudySession with SM-2, timer, shuffle, wrong-card replay
"""
import random, time
from app import database as db


class StudySession:
    def __init__(self, deck_id, mode="due", tag_filter=None, shuffle=False):
        self.deck_id = deck_id
        self.mode = mode
        self.tag_filter = tag_filter
        self.shuffle = shuffle
        self.session_id = None
        self._card_start_time = None

        cards = db.get_due_cards(deck_id, tag_filter) if mode == "due" else db.get_cards(deck_id, tag_filter)

        if mode == "random":
            random.shuffle(cards)
            cards = cards[:20]
        elif shuffle:
            random.shuffle(cards)

        self.original_queue = list(cards)
        self.queue = list(cards)
        self.total = len(self.queue)
        self.index = 0
        self.correct = 0
        self.wrong_cards = []

        if self.total > 0:
            self.session_id = db.start_session(deck_id, mode)

    @property
    def current_card(self):
        return self.queue[self.index] if self.index < len(self.queue) else None

    @property
    def is_done(self):
        return self.index >= len(self.queue)

    @property
    def progress(self):
        return self.index, len(self.queue)

    def start_timer(self):
        self._card_start_time = time.time()

    def answer(self, quality):
        card = self.current_card
        if card is None:
            return False
        elapsed = time.time() - self._card_start_time if self._card_start_time else 0
        db.update_card_sm2(card["id"], quality)
        db.log_card_result(self.session_id, card["id"], quality, elapsed)
        correct = quality >= 3
        if correct:
            self.correct += 1
        else:
            self.wrong_cards.append(card)
        self.index += 1
        self._card_start_time = None
        return correct

    def restart_wrong(self):
        if not self.wrong_cards:
            return False
        self.queue = list(self.wrong_cards)
        self.wrong_cards = []
        self.index = 0
        self.total = len(self.queue)
        return True

    def finish(self):
        if self.session_id:
            db.end_session(self.session_id, len(self.original_queue), self.correct)
            db.update_streak()
            db.log_daily_progress(len(self.original_queue))

    def summary(self):
        pct = round(self.correct / len(self.original_queue) * 100) if self.original_queue else 0
        return {"total": len(self.original_queue), "correct": self.correct,
                "wrong": len(self.original_queue) - self.correct,
                "accuracy": pct, "wrong_cards": self.wrong_cards}
