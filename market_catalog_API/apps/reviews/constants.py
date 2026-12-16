from datetime import timedelta

MODERATION_TIMEOUT = timedelta(hours=24)

NEW_REVIEW_SUBJECT = "New review for {product}"
NEW_REVIEW_MESSAGE = (
    "{author} rated {product} {rating}/5 and wrote:\n\n"
    "{comment}\n\n"
    "Review #{review_id} is waiting for moderation."
)

OVERDUE_REVIEWS_SUBJECT = "{count} review(s) waiting for moderation"
OVERDUE_REVIEWS_MESSAGE = (
    "These reviews have been waiting for moderation "
    "for more than {hours} hours:\n\n{lines}"
)
OVERDUE_REVIEW_LINE = (
    "#{review_id} {product} by {author}, "
    "since {created:%Y-%m-%d %H:%M} UTC"
)
