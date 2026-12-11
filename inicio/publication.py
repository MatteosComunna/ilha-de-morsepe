"""Temporary public-release controls for chapter content."""


# Chapter source and database content stay intact while this release is audited.
TEMPORARILY_WITHHELD_CHAPTERS = {('literatura', 8)}


def is_temporarily_withheld_chapter(capitulo):
    return (capitulo.formato, capitulo.numero) in TEMPORARILY_WITHHELD_CHAPTERS


def exclude_withheld_chapters(queryset, user, relation_prefix=''):
    if user.is_staff:
        return queryset

    for formato, numero in TEMPORARILY_WITHHELD_CHAPTERS:
        queryset = queryset.exclude(**{
            f'{relation_prefix}formato': formato,
            f'{relation_prefix}numero': numero,
        })
    return queryset
