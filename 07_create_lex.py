import logging
import pandas as pd
import json
import uuid
import os
from dotenv import load_dotenv

import LexData
from LexData.language import en
from LexData.claim import Claim
import requests


    
# Load environment variables from .env file
load_dotenv()

logging.basicConfig(level=logging.INFO)

# Get credentials from environment variables
wiki_username = os.getenv("WIKI_USERNAME")
wiki_password = os.getenv("WIKI_PASSWORD")
wiki_email = os.getenv("WIKI_EMAIL")
quickstatement_token = os.getenv("QUICKSTATEMENT_TOKEN")

if not wiki_username or not wiki_password:
    raise ValueError("WIKI_USERNAME and WIKI_PASSWORD must be set in .env file")

repo = LexData.WikidataSession(wiki_username, wiki_password)
categories = {
    "noun": "Q1084",
    "substantiivi": "Q1084",
    "adjective": "Q34698",
    "adjektiivi": "Q34698",
    "verb": "Q24905",
    "verbi": "Q24905",
    "adverb": "Q380057",
    "adverbi": "Q380057",
    "proper noun": "Q147276",
    "erillisnimi": "Q147276",
}

def add(lang_code, lemma, category, suru_id, ks, sv_gloss, betydelse_objekt):
    category_id = categories.get(category, None)
    if category_id is None:
        raise ValueError(f"Unknown category for {lang_code} {lemma}: {category}")

    # Find or create lexeme
    if lang_code == "fi":
        fi = LexData.Language("fi", "Q1412")
    else:
        raise ValueError(f"Language not supported: {lang_code}")
    L2 = LexData.get_or_create_lexeme(repo, lemma, fi, category_id)
    lexeme_id = L2['id']
    print(f"Found or created lexeme {lang_code}:{lemma}, {category}, URL: https://www.wikidata.org/wiki/Lexeme:{lexeme_id}")

    suru_added = False
    ks_added = False

    # Add P12682 claim to the lexeme with suru_id
    if suru_id is not None or ks is not None:
        suru_property = "P12682"
        ks_property = "P9773"
        suru_value = suru_id.replace("SURU_", "") if suru_id else None
        ks_value = lemma if ks == "KS" else None
        
        # Use Wikidata API directly with proper authentication
        api_url = "https://www.wikidata.org/w/api.php"
        
        # Create session and authenticate
        session = requests.Session()
        session.headers.update({
            'User-Agent': f'SuruWikidataBot/1.0 (https://github.com/robertsilen/suru-wikidata; {wiki_email})'
        })
        
        # Step 1: Get login token
        login_token_params = {
            'action': 'query',
            'meta': 'tokens',
            'type': 'login',
            'format': 'json'
        }
        
        login_token_response = session.get(api_url, params=login_token_params)
        if login_token_response.status_code != 200:
            print(f"Failed to get login token. Status: {login_token_response.status_code}")
            return None
            
        login_token_data = login_token_response.json()
        login_token = login_token_data['query']['tokens']['logintoken']
        print(f"Got login token: {login_token}")
        
        # Step 2: Perform login
        login_data = {
            'action': 'login',
            'lgname': wiki_username,
            'lgpassword': wiki_password,
            'lgtoken': login_token,
            'format': 'json'
        }
        
        login_response = session.post(api_url, data=login_data)
        if login_response.status_code != 200:
            print(f"Failed to login. Status: {login_response.status_code}")
            return None
            
        login_result = login_response.json()
        if login_result.get('login', {}).get('result') != 'Success':
            print(f"Login failed: {login_result}")
            return None
            
        print("Successfully logged in to Wikidata")
        
        # Step 3: Get CSRF token for editing
        csrf_token_params = {
            'action': 'query',
            'meta': 'tokens',
            'type': 'csrf',
            'format': 'json'
        }
        
        csrf_response = session.get(api_url, params=csrf_token_params)
        if csrf_response.status_code == 200:
            csrf_data = csrf_response.json()
            csrf_token = csrf_data['query']['tokens']['csrftoken']
            print(f"Got CSRF token: {csrf_token}")
            
            # Step 4: Check if P12682 claim already exists
            print(f"Checking if lexeme {lexeme_id} already has P12682 claim...")
            entity_data_url = f"https://www.wikidata.org/wiki/Special:EntityData/{lexeme_id}.json"
            entity_response = session.get(entity_data_url)
            
            suru_id_exists = False
            ks_id_exists = False
            if entity_response.status_code == 200:
                entity_data = entity_response.json()
                claims = entity_data['entities'][lexeme_id].get('claims', {})
                if 'P12682' in claims:
                    existing_values = [claim['mainsnak']['datavalue']['value'] for claim in claims['P12682']]
                    #print(f"Lexeme {lexeme_id} already has P12682 claims with values: {existing_values}")
                    if suru_value in existing_values:
                        print(f"Suru ID '{suru_value}' already exists on lexeme {lexeme_id}, skipping.")
                        suru_id_exists = True
                    else:
                        print(f"Different Suru ID exists, but adding new one: '{suru_value}'")
                else:
                    print(f"No P12682 claims found on lexeme {lexeme_id}")
                if 'P9773' in claims:
                    existing_values = [claim['mainsnak']['datavalue']['value'] for claim in claims['P9773']]
                    if ks_value in existing_values:
                        print(f"KS ID '{ks_value}' already exists on lexeme {lexeme_id}, skipping.")
                        ks_id_exists = True
                    else:
                        print(f"Different KS ID exists, but adding new one: '{ks_value}'")
                else:
                    print(f"No P9773 claims found on lexeme {lexeme_id}")
            else:
                print(f"Failed to fetch entity data for {lexeme_id}, proceeding with claim addition.")
            
            # Step 5: Add the P12682 claim only if suru_id is provided and doesn't exist
            if suru_id is not None and not suru_id_exists:
                claim_data = {
                    'action': 'wbcreateclaim',
                    'entity': lexeme_id,
                    'snaktype': 'value',
                    'property': suru_property,
                    'value': json.dumps(suru_value),
                    'token': csrf_token,
                    'format': 'json'
                }
                
                print(f"Adding claim with data: {claim_data}")
                
                claim_response = session.post(api_url, data=claim_data)
                if claim_response.status_code == 200:
                    result = claim_response.json()
                    if 'success' in result:
                        print(f"Successfully added Suru_ID (P12682) claim with value '{suru_value}' to lexeme {lexeme_id}")
                        suru_added = True
                    else:
                        print(f"Failed to add claim. Response: {result}")
                else:
                    print(f"Failed to add claim. Status: {claim_response.status_code}, Response: {claim_response.text}")
            elif suru_id is not None:
                print(f"Skipped adding Suru_ID claim as it already exists on lexeme {lexeme_id}")
            
            # Step 6: Add the P9773 claim only if ks is provided and doesn't exist
            if ks is not None and not ks_id_exists:
                claim_data = {
                    'action': 'wbcreateclaim',
                    'entity': lexeme_id,
                    'snaktype': 'value',
                    'property': ks_property,
                    'value': json.dumps(ks_value),
                    'token': csrf_token,
                    'format': 'json'
                }
                print(f"Adding claim with data: {claim_data}")
                claim_response = session.post(api_url, data=claim_data)
                if claim_response.status_code == 200:
                    result = claim_response.json()
                    if 'success' in result:
                        print(f"Successfully added KS ID (P9773) claim with value '{ks_value}' to lexeme {lexeme_id}")
                        ks_added = True
                    else:
                        print(f"Failed to add claim. Response: {result}")
                else:
                    print(f"Failed to add claim. Status: {claim_response.status_code}, Response: {claim_response.text}")
            elif ks is not None:
                print(f"Skipped adding KS ID claim as it already exists on lexeme {lexeme_id}")
        else:
            print(f"Failed to get CSRF token. Status: {csrf_response.status_code}, Response: {csrf_response.text}")
    

    # Add sense to lexeme
    if len(L2.senses) == 0 and sv_gloss is not None and betydelse_objekt is not None:
        L2.createSense(
            {"sv": sv_gloss},
            claims={"P5137": [betydelse_objekt]},
        )
        print(f"Added sense for {lang_code}:{lemma}, {category}, URL: https://www.wikidata.org/wiki/Lexeme:{lexeme_id}")
    else:
        print(f"Did not add sense for {lang_code}:{lemma}, {category}, URL: https://www.wikidata.org/wiki/Lexeme:{lexeme_id}")
    
    # Return the lexeme ID and URL
    return {
        'lexeme_id': lexeme_id,
        'lexeme_url': f"https://www.wikidata.org/wiki/Lexeme:{lexeme_id}",
        'suru_added': suru_added,
        'ks_added': ks_added,
    }

def process_excel_file(filename, first_row=0, last_row=None):
    """
    Read Excel file and iterate through specified rows, processing each row and saving results to output XLSX.
    
    Args:
        filename (str): Path to the Excel file
        first_row (int): First row to process (0-based index, default: 0)
        last_row (int): Last row to process (0-based index, default: None for all rows)
    """
    # Read Excel file with first row as header
    df = pd.read_excel(filename, header=0)
    
    # Determine the range of rows to process
    if last_row is None:
        last_row = len(df) - 1
    
    # Ensure first_row and last_row are within bounds
    first_row = max(0, first_row)
    last_row = min(len(df) - 1, last_row)
    
    print(f"Processing rows {first_row} to {last_row} from {filename}")
    
    # Create a list to store results
    results = []
    
    # Iterate through specified range of rows
    for index in range(first_row, last_row + 1):
        row = df.iloc[index]
        # Get the values from specified columns
        headword = row['headword']
        
        # Handle empty/NaN values in Sanaluokka column
        sanaluokka_value = row['Sanaluokka']
        if pd.isna(sanaluokka_value) or sanaluokka_value == '':
            print(f"SKIPPING row {index}: Empty Sanaluokka (category) field")
            # Create a dictionary with all original row data plus error info
            output_row = row.to_dict()
            output_row['lexeme_id'] = None
            output_row['lexeme_url'] = None
            output_row['suru_added'] = 0
            output_row['ks_added'] = 0
            output_row['error'] = "Empty Sanaluokka (category) field"
            results.append(output_row)
            continue
        
        category = str(sanaluokka_value).split(",")[0]
        suru_id = row['suru_id']
        ks = row['ks']
        sv_gloss = None # row['Lsv']
        betydelse_objekt = None # row['p5137']
        
        print(f"\nProcessing row {index}: {headword}, {category}, {suru_id}, {ks}, {sv_gloss}, {betydelse_objekt}")
        
        # Call the add function and get the result
        try:
            result = add("fi", headword, category, suru_id, ks, sv_gloss, betydelse_objekt)
        except ValueError as e:
            if "Unknown category" in str(e):
                print(f"SKIPPING row {index}: {str(e)}")
                # Create a dictionary with all original row data plus error info
                output_row = row.to_dict()
                output_row['lexeme_id'] = None
                output_row['lexeme_url'] = None
                output_row['suru_added'] = 0
                output_row['ks_added'] = 0
                output_row['error'] = str(e)
                results.append(output_row)
                continue
            else:
                # Re-raise other ValueError exceptions
                raise
        
        # Create a dictionary with all original row data plus the new columns
        output_row = row.to_dict()
        
        # Add the new columns from the result
        if result:
            output_row['lexeme_id'] = result['lexeme_id']
            output_row['lexeme_url'] = result['lexeme_url']
            output_row['suru_added'] = 1 if result['suru_added'] else 0
            output_row['ks_added'] = 1 if result['ks_added'] else 0
            output_row['error'] = None
        else:
            # Handle case where add function returns None
            output_row['lexeme_id'] = None
            output_row['lexeme_url'] = None
            output_row['suru_added'] = 0
            output_row['ks_added'] = 0
            output_row['error'] = "Add function returned None"
        
        results.append(output_row)
    
    # Create a DataFrame from the results
    output_df = pd.DataFrame(results)
    
    # Save to output XLSX file
    output_filename = "07_output_suom.xlsx"
    output_df.to_excel(output_filename, index=False)
    print(f"\nResults saved to {output_filename}")
    print(f"Processed {len(results)} rows")
    
    return output_df


# Exempel
# exempel add("fi", "haaste", "noun", "SURU_7107788c441b76dfdb12e2eb7ab5a1a2", "utmaning", "Q16511806")

if __name__ == "__main__":
    print("Starting to process Excel file")
    # Call the add function with the specified parameters
    #result = add("fi", "ahdistus", "noun", "SURU_41cbdad8eb8b893888f5e7a92e128e77", None, None)

    # Process Excel file - demo with first row only
    #process_excel_file("05_vanligaste.xlsx", first_row=0, last_row=1000)
    process_excel_file("05_suom_lista2.xlsx", first_row=10, last_row=20)
