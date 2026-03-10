#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Validation of botanical metadata using external metadata and lxml
=================================================================

Input files:
 - bignoniaceae.csv, this is a metadata file exported from zotero
 - test.csv, this is a shortened version of Julianas big csv-list

Output:
 - validation_results.csv with validation results
"""

import re
import pandas as pd
from lxml import etree
from pathlib import Path


def parse_xml(path):
    """
    This function reads an XML file and gets its main part so the program can look inside the file.
    """
    parser = etree.XMLParser(ns_clean=True, recover=True)
    return etree.parse(str(path), parser).getroot()


def normalize_space(s):
    """
    This function cleans up spaces in text by making sure there is only one space between words and removing extra spaces at the start or end.
    """
    return re.sub(r'\s+', ' ', str(s or "")).strip()


def extract_base_species(name):
    """
    Extracts genus and species from a full taxonomic name. Assumes genus and species are first two words.
    """
    parts = str(name).split()
    if len(parts) >= 2:
        return " ".join(parts[:2])
    return name


def get_search_patterns(genus_species):
    """
    Generate regex patterns for matching genus+species name:
    - Full name: "Cydista pubescens"
    - Abbreviated: "C. pubescens"
    - With authority: "Cydista pubescens Blake" or "C. pubescens Blake"
    - With uncertainty: "T.? mansoana" or "Tabebuia? mansoana"

    Returns list of compiled regex patterns.
    The pattern ensures genus (full or abbreviated) MUST be present.
    """
    parts = genus_species.split()
    if len(parts) < 2:
        return [re.compile(re.escape(genus_species.lower()))]

    genus, species = parts[0], parts[1]
    genus_lower = genus.lower()
    species_lower = species.lower()

    patterns = [
        # Full genus + species (allows anything after species - authority names, etc.)
        # Example: "cydista pubescens" matches "cydista pubescens blake" or just "cydista pubescens"
        re.compile(r'\b' + re.escape(genus_lower) + r'\s+' + re.escape(species_lower) + r'(?:\s|$|[,;.\)])'),

        # Abbreviated genus + species (allows anything after)
        # Example: "c. pubescens" or "c pubescens blake"
        re.compile(r'\b' + re.escape(genus[0].lower()) + r'\.?\s+' + re.escape(species_lower) + r'(?:\s|$|[,;.\)])'),

        # Full genus with optional "?" + species
        # Example: "tabebuia? mansoana" or "tabebuia ? mansoana"
        re.compile(r'\b' + re.escape(genus_lower) + r'\s*\?\s*' + re.escape(species_lower) + r'(?:\s|$|[,;.\)])'),

        # Abbreviated genus with optional "?" + species
        # Example: "t.? mansoana" or "t. ? mansoana" or "t? mansoana"
        re.compile(
            r'\b' + re.escape(genus[0].lower()) + r'\.?\s*\?\s*' + re.escape(species_lower) + r'(?:\s|$|[,;.\)])'),
    ]

    return patterns


def match_taxon_name(search_name, tn_elem):
    """
    Returns True if search_name matches in taxonomicName text with proper genus matching.
    MUST match genus (full or abbreviated) + species - NOT just species alone!

    Handles:
    - Authority names after species (e.g., "Cydista pubescens Blake")
    - Uncertainty markers (e.g., "T.? mansoana")
    - Text in <emphasis> or directly in <taxonomicName>
    """
    # Get all text from taxonomicName element (including all nested content)
    full_text = normalize_space(''.join(tn_elem.itertext())).lower()

    # Generate search patterns (requires genus match)
    search_patterns = get_search_patterns(search_name)

    # Check if any pattern matches in full text
    for pattern in search_patterns:
        if pattern.search(full_text):
            return True

    return False


def find_taxonomic_block_ids(root, name, fuzzy=True, return_found_flag=False):
    """
    Finds block IDs of <paragraph> elements in the XML where a <taxonomicName>
    contains the given name (with optional fuzzy matching on genus + species).

    Handles nested elements like <emphasis> within <taxonomicName>.
    Handles abbreviated genus names (e.g., "A. calderonii" for "Adenocalymma calderonii").
    Handles authority names after species (e.g., "Cydista pubescens Blake").
    Handles uncertainty markers (e.g., "T.? mansoana").
    Handles taxonomicNames with or without blockIds.
    Handles multiple paragraphs with the same blockId (deduplicates automatically).
    Handles paragraphs WITHOUT blockId by looking up the tree for parent blockIds.

    IMPORTANT: Always requires genus (full or abbreviated) to match - never matches species alone!

    Args:
        root (etree.Element): Root of parsed XML document.
        name (str): Taxonomic name to search for.
        fuzzy (bool): If True, search only genus + species (first two words).
        return_found_flag (bool): If True, returns tuple (bids, found_any) where found_any
                                 indicates if any match was found (even without blockId).

    Returns:
        list or tuple: List of unique blockId strings where name was found.
                      If return_found_flag=True, returns (list, bool) tuple.
    """
    bids = set()  # Use set to automatically eliminate duplicates
    search_name = extract_base_species(name) if fuzzy else normalize_space(name)
    found_any = False

    # First, try to find taxonomicName directly within paragraphs
    for para in root.findall('.//paragraph'):
        bid = para.get('blockId')
        for tn in para.findall('.//taxonomicName'):
            if match_taxon_name(search_name, tn):
                found_any = True

                # If this paragraph has a blockId, use it
                if bid and bid.strip():
                    bids.add(bid)
                else:
                    # If paragraph has no blockId, look up the tree for a parent element with blockId
                    parent = para.getparent()
                    while parent is not None:
                        parent_bid = parent.get('blockId')
                        if parent_bid and parent_bid.strip():
                            bids.add(parent_bid)
                            break
                        parent = parent.getparent()

                break  # Break inner loop, continue checking other paragraphs

    # If nothing found in paragraphs, search taxonomicNames that might be elsewhere
    # (for robustness, in case structure changes)
    if not found_any:
        for tn in root.findall('.//taxonomicName'):
            if match_taxon_name(search_name, tn):
                found_any = True
                # Try to find parent paragraph and get its blockId
                para = tn.getparent()
                while para is not None and para.tag != 'paragraph':
                    para = para.getparent()

                if para is not None:
                    bid = para.get('blockId')
                    if bid and bid.strip():
                        bids.add(bid)
                    else:
                        # If paragraph has no blockId, walk up to find one
                        parent = para.getparent()
                        while parent is not None:
                            parent_bid = parent.get('blockId')
                            if parent_bid and parent_bid.strip():
                                bids.add(parent_bid)
                                break
                            parent = parent.getparent()
                break

    if return_found_flag:
        return list(bids), found_any  # Convert set back to list
    return list(bids)  # Convert set back to list


def extract_xml_meta(root):
    """
    Extracts metadata (year, author, title) from the XML root attributes or elements.

    Args:
        root (etree.Element): Root element of the XML document.

    Returns:
        dict: Dictionary with keys 'year_xml', 'author_xml', 'title_xml'.
    """
    meta = {
        'year_xml': root.get('docDate') or root.get('mods:year') or root.get('mods:pubDate'),
        'author_xml': root.get('docAuthor') or root.get('mods:author'),
    }
    title = root.get('docTitle') or root.get('mods:title')
    if not title:
        elem = root.find('.//docTitle')
        title = elem.text if elem is not None else None
    meta['title_xml'] = normalize_space(title)
    return meta


def validate_row(row, meta_df):
    """
    Validates one row of the test.csv against meta_df and XML content.

    Args:
        row (pd.Series): One row from test.csv
        meta_df (pd.DataFrame): Metadata DataFrame loaded from bignoniaceae.csv

    Returns:
        dict: Validation results for this row including matches and errors.
    """
    key = row['citation_key_Zotero']
    res = {'citation_key_Zotero': key}

    # Lookup metadata row by citation key
    md = meta_df[meta_df['Key'] == key]
    if md.empty:
        res['error'] = 'Metadata not found'
        return res
    md = md.iloc[0]

    xml_path = Path(md['Doc_Name'])
    if not xml_path.exists():
        res['error'] = f"XML '{md['Doc_Name']}' not found"
        return res

    # This function reads metadata from the XML file.
    root = parse_xml(xml_path)
    xml_meta = extract_xml_meta(root)

    # Compare publication years from CSV and XML
    res['year_csv'] = str(md['Publication Year'])
    res['year_xml'] = xml_meta['year_xml']
    res['year_match'] = (res['year_csv'] == res['year_xml'])

    # Compare author last names from CSV and XML
    last_csv = normalize_space(md['Author']).split(',')[0].lower()
    last_xml = normalize_space(xml_meta['author_xml']).split(',')[0].lower()
    res['author_csv'] = md['Author']
    res['author_xml'] = xml_meta['author_xml']
    res['author_match'] = (last_csv == last_xml)

    # Compare titles from CSV and XML (case insensitive)
    title_csv = normalize_space(md['Title']).lower()
    title_xml = normalize_space(xml_meta['title_xml']).lower()
    res['title_csv'] = md['Title']
    res['title_xml'] = xml_meta['title_xml']
    res['title_match'] = (title_csv == title_xml)

    # Find in XML blocks where acceptedName appears (fuzzy on genus + species)
    acc = row['acceptedName']
    acc_bids, acc_found = find_taxonomic_block_ids(root, acc, fuzzy=True, return_found_flag=True)
    res['accepted_found'] = acc_found
    res['accepted_name'] = acc
    res['accepted_block_ids'] = acc_bids if (
                acc_found and acc_bids) else None  # NEW: Only set list if found AND has blockIds

    # Validate synonym
    syn = row.get('synonymName')
    if pd.isna(syn) or syn in ('withoutSynonym', 'NA', '', None):
        # No synonym found, mark accordingly
        res.update({
            'synonym': 'no synonym to be found',
            'synonym_found': 'no synonym to be found',
            'taxonomicWork': row.get('taxonomicWork', ''),
            'synonym_block_ids': None,
            'same_block': False
        })
    else:
        # Find blocks where synonym occurs and check if any block is common with acceptedName blocks
        syn_bids, syn_found = find_taxonomic_block_ids(root, syn, fuzzy=True, return_found_flag=True)

        # Calculate overlap only if both lists exist and are not empty
        if acc_bids and syn_bids:
            block_overlap = set(acc_bids) & set(syn_bids)
        else:
            block_overlap = set()

        res['synonym'] = syn
        res['synonym_found'] = syn_found
        res['taxonomicWork'] = row.get('taxonomicWork', '')
        res['synonym_block_ids'] = syn_bids if (
                    syn_found and syn_bids) else None  # NEW: Only set list if found AND has blockIds
        res['same_block'] = bool(block_overlap)

    return res


def main():
    # Load the metadata CSV and test CSV files
    meta_df = pd.read_csv('bignoniaceae.csv', sep=',', quotechar='"')
    taxo_df = pd.read_csv('test.csv', sep=';', encoding='latin1')

    # Validate each row and collect results
    results = [validate_row(r, meta_df) for _, r in taxo_df.iterrows()]
    df = pd.DataFrame(results)

    # Reorder columns to place new columns in logical order
    cols = df.columns.tolist()

    # Define desired column order
    desired_order = [
        'citation_key_Zotero',
        'year_csv', 'year_xml', 'year_match',
        'author_csv', 'author_xml', 'author_match',
        'title_csv', 'title_xml', 'title_match',
        'accepted_found', 'accepted_name', 'accepted_block_ids',  # accepted columns together
        'synonym', 'synonym_found', 'taxonomicWork', 'synonym_block_ids',  # synonym columns together
        'same_block'  # comparison at the end
    ]

    # Add any columns that exist in df but not in desired_order (e.g., 'error')
    remaining_cols = [col for col in cols if col not in desired_order]
    final_order = desired_order + remaining_cols

    # Filter to only include columns that actually exist in the dataframe
    final_order = [col for col in final_order if col in cols]

    df = df[final_order]

    # Write results to CSV file
    df.to_csv('validation_results.csv', index=False, encoding='utf-8')
    print("Validation complete. Output saved to 'validation_results.csv'")


if __name__ == '__main__':
    main()
