#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Debug script for Arrabidaea pentstemonoides blockId issue
"""

import re
from lxml import etree


def parse_xml(path):
    parser = etree.XMLParser(ns_clean=True, recover=True)
    return etree.parse(str(path), parser).getroot()


def normalize_space(s):
    return re.sub(r'\s+', ' ', str(s or "")).strip()


def debug_arrabidaea():
    root = parse_xml('1973 - Gentry - Flora of Panama, Part IX, Family 172. Bignoniaceae.xml')

    search_term = "pentstemonoides"

    print("=" * 70)
    print("SEARCHING FOR: 'Arrabidaea pentstemonoides'")
    #print("=" * 70)

    # Method 1: Search within paragraphs (your current approach)
    print("\n--- METHOD 1: Search in <paragraph> elements ---")
    found_in_para = 0
    for para in root.findall('.//paragraph'):
        bid = para.get('blockId')
        pageNum = para.get('pageNumber')

        for tn in para.findall('.//taxonomicName'):
            full_text = normalize_space(''.join(tn.itertext()))

            if search_term in full_text.lower():
                found_in_para += 1
                print(f"\n✅ FOUND in paragraph:")
                print(f"   Text: {full_text}")
                print(f"   blockId: {bid}")
                print(f"   pageNumber: {pageNum}")
                print(f"   blockId is None: {bid is None}")
                print(f"   blockId value: '{bid}'")

                # Check parent element
                parent = para.getparent()
                print(f"   Parent element: <{parent.tag if parent is not None else 'None'}>")

    print(f"\nTotal found in paragraphs: {found_in_para}")

    # Method 2: Search ALL taxonomicName elements (regardless of parent)
    print("\n--- METHOD 2: Search ALL <taxonomicName> elements ---")
    found_total = 0
    for tn in root.findall('.//taxonomicName'):
        full_text = normalize_space(''.join(tn.itertext()))

        if search_term in full_text.lower():
            found_total += 1

            # Find parent paragraph
            parent = tn.getparent()
            para = parent

            # Walk up the tree to find paragraph
            while para is not None and para.tag != 'paragraph':
                para = para.getparent()

            if para is not None:
                bid = para.get('blockId')
                pageNum = para.get('pageNumber')
                print(f"\n✅ FOUND:")
                print(f"   Text: {full_text}")
                print(f"   Parent: <{parent.tag}>")
                print(f"   Paragraph found: Yes")
                print(f"   blockId: {bid}")
                print(f"   pageNumber: {pageNum}")
            else:
                print(f"\n⚠️ FOUND but NO paragraph parent:")
                print(f"   Text: {full_text}")
                print(f"   Direct parent: <{parent.tag}>")

                # Show ancestry
                ancestors = []
                ancestor = parent
                while ancestor is not None:
                    ancestors.append(ancestor.tag)
                    ancestor = ancestor.getparent()
                print(f"   Ancestry: {' > '.join(ancestors[:5])}")

    print(f"\nTotal found (all): {found_total}")


if __name__ == '__main__':
    debug_arrabidaea()
