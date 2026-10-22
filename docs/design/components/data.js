window.ComplianceData = {
  "provenance": {
    "prepared_at_utc": "2026-10-20T14:03:35.262596+00:00",
    "schema": "docs/data_schema.md",
    "agent_state": "src/agents/state.py",
    "meaning": "Only observed source records and deterministic counts. These are dataset statistics and upstream annotations, not production review metrics.",
    "unknown_fields": "No user/auth, deadlines/customer, review timestamps, version histories, token usage, latency or model accuracy fields exist."
  },
  "counts": {
    "contracts.jsonl": 510,
    "clauses.jsonl": 9716,
    "laws.jsonl": 30523,
    "cases.jsonl": 417,
    "corpus.jsonl": 41166
  },
  "contract_type_counts": {
    "其他": 460,
    "劳务": 44,
    "销售": 5,
    "租赁": 1
  },
  "clause_type_counts": {
    "其他": 7643,
    "租赁": 849,
    "劳务": 1224
  },
  "upstream_clause_risk_score_counts": {
    "0": 3244,
    "1": 398,
    "2": 4283,
    "3": 522,
    "4": 1269
  },
  "law_status_counts": {
    "现行有效": 23490,
    "历史版本": 1198,
    "已废止": 1003,
    "已被修改": 505
  },
  "contracts": [
    {
      "record_id": "cuad:f71b4149a185d0167321979c",
      "contract_id": "cuad:f71b4149a185d0167321979c",
      "record_kind": "contract",
      "title": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT",
      "type": "其他",
      "original_type": "DISTRIBUTOR AGREEMENT",
      "risk_score": null,
      "source": {
        "dataset": "CUAD",
        "path": "data/raw/cuad/data.zip",
        "record_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT",
        "split": "train",
        "upstream_url": "https://github.com/TheAtticusProject/cuad",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_verification_url": "https://www.atticusprojectai.org/legal/",
        "archive_member": "CUADv1.json",
        "annotation_origin": "expert_annotated",
        "dataset_version": "aok_v1.0"
      },
      "text": "EXHIBIT 10.6\n\n                              DISTRIBUTOR AGREEMENT\n\n         THIS  DISTRIBUTOR  AGREEMENT (the  \"Agreement\")  is made by and between Electric City Corp.,  a Delaware  corporation  (\"Company\")  and Electric City of Illinois LLC (\"Distributor\") this 7th day of September, 1999.\n\n                                    RECITALS\n\n         A. The  Company's  Business.  The Company is  presently  engaged in the business  of selling an energy  efficiency  device,  which is  referred to as an \"Energy  Saver\"  which may be improved  or  otherwise  changed  from its present composition (the \"Products\").  The Company may engage in the business of selling other  products  or  other  devices  other  than  the  Products,  which  will be considered  Products if Distributor  exercises its options pursuant to Section 7 hereof.\n\n         B. Representations.  As an inducement to the Company to enter into this Agreement,  the  Distributor  has  represented  that  it has or  will  have  the facilities,  personnel,  and financial capability to promote the sale and use of Products.  As an  inducement  to  Distributor  to enter into this  Agreement the Company has  represented  that it has the  facilities,  personnel  and financial capability to have the Products  produced and supplied as needed pursuant to the terms hereof.\n\n         C. The Distributor's  Objectives.  The Distributor  desires to become a distributor  for the Company and to develop  demand for and sell and  distribute Products  solely  for the use within the State of  Illinois,  including  but not limited to public  and  private  entities,  institutions,  corporations,  public schools, park districts,  corrections facilities,  airports,  government housing authorities and other government agencies and facilities (the \"Market\").\n\n         D. The Company's  Appointment.  The Company appoints the Distributor as an  exclusive  distributor  of Products in the Market,  subject to the terms and conditions of this Agreement.\n\n         1.       ESTABLISHMENT OF DISTRIBUTORSHIP\n\n                  1.1      Grant  and   Acceptance.   Company  hereby   appoints                            Distributor as Company's exclusive distributor within                            the Market and grants to  Distributor  the  exclusive                            right  to sell and  distribute  Products  within  the                            Market,   and   Distributor   hereby   accepts   such                            appointmen",
      "excerpt_is_partial": true,
      "excerpt_start": 0,
      "excerpt_end": 2500,
      "clauses": [
        {
          "text": "DISTRIBUTOR AGREEMENT",
          "clause_type": "Document Name",
          "qa_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT__Document Name",
          "paragraph_index": 0,
          "answer_start": 44,
          "start": 44,
          "end": 65
        },
        {
          "text": "Distributor",
          "clause_type": "Parties",
          "qa_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 244,
          "start": 244,
          "end": 255
        },
        {
          "text": "Electric City Corp.",
          "clause_type": "Parties",
          "qa_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 148,
          "start": 148,
          "end": 167
        },
        {
          "text": "Company",
          "clause_type": "Parties",
          "qa_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 197,
          "start": 197,
          "end": 204
        },
        {
          "text": "Electric City of Illinois LLC",
          "clause_type": "Parties",
          "qa_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 212,
          "start": 212,
          "end": 241
        },
        {
          "text": "7th day of September, 1999.",
          "clause_type": "Agreement Date",
          "qa_id": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT__Agreement Date",
          "paragraph_index": 0,
          "answer_start": 263,
          "start": 263,
          "end": 290
        }
      ],
      "type_method": "weak_rule_v1",
      "risk_score_scale": null,
      "law_ref": []
    },
    {
      "record_id": "cuad:43ab152a17a15599415d197d",
      "contract_id": "cuad:43ab152a17a15599415d197d",
      "record_kind": "contract",
      "title": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT",
      "type": "其他",
      "original_type": "Promotion and Distribution Agreement",
      "risk_score": null,
      "source": {
        "dataset": "CUAD",
        "path": "data/raw/cuad/data.zip",
        "record_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT",
        "split": "train",
        "upstream_url": "https://github.com/TheAtticusProject/cuad",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_verification_url": "https://www.atticusprojectai.org/legal/",
        "archive_member": "CUADv1.json",
        "annotation_origin": "expert_annotated",
        "dataset_version": "aok_v1.0"
      },
      "text": "Exhibit 10.26    CONFIDENTIAL TREATMENT HAS BEEN REQUESTED AS TO CERTAIN PORTIONS OF THIS DOCUMENT. EACH SUCH PORTION,  WHICH HAS BEEN OMITTED HEREIN AND REPLACED WITH AN ASTERISK [*], HAS BEEN FILED SEPARATELY WITH THE  SECURITIES AND EXCHANGE COMMISSION.     PROMOTION AND DISTRIBUTION AGREEMENT     This Promotion and Distribution Agreement including all exhibits (collectively referred to as the \"Agreement\"), effective as of 1 August 2011 (the  \"Effective Date\"), is made by and between Whitesmoke Inc., with registered offices/principle place of business at 501 Silverside Road, Suite 105,  Wilmington DE 19809, USA, (\"Distributor\"), and Google Inc whose principle place of business is at 1600 Amphitheatre Parkway, Mountain View,  CA 94043, USA (\"Google\").\n\n\n\n   \"Bundle\" means the Distribution Products bundled with the Distributor App(s).     \"Chrome Browser\" means the machine-readable binary code version of the Google Chrome browser provided to Distributor in connection with  this Agreement, and any modifications or updates to it that Google may provide to Distributor.     \"Chrome Browser Installer\" means: (a) the machine-readable binary code version of the installer provided to Distributor in connection with this  Agreement that installs the Chrome Browser, and any modifications, updates or upgrades to it that Google may provide to Distributor; and (b) the  Chrome Browser Criteria Checker.     \"Chrome Use Event\" means an event that indicates an [* ] has occurred.     \"Chrome Server Communication\" means a communication that, as determined solely by Google, is sent for the purpose of indicating that an End  User: (a) is [* ] to the [* ]; and (b) has kept the [* ] open for a minimum of [* ] during a [* ] (whether during the [* ] or a [* ] of the Chrome  Browser).     \"Criteria Checker\" means a set of software routines (and any updates to them) provided to Distributor by Google, as part of a software library,  that check certain criteria (as determined by Google and modified by Google from time to time) to determine if the Chrome Browser or Google  Toolbar (as applicable) can be installed on an End User's operating system. Accordingly, \"Chrome Browser Criteria Checker\" means the Criteria  Checker provided by Google in respect of the Chrome Browser and \"Google Toolbar Criteria Checker\" means the Criteria Checker provided by  Google in respect of the Google Toolbar.     \"Distributor App(s)\" means the following application (and successor versions of such software)",
      "excerpt_is_partial": true,
      "excerpt_start": 0,
      "excerpt_end": 2500,
      "clauses": [
        {
          "text": "Promotion and Distribution Agreement",
          "clause_type": "Document Name",
          "qa_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT__Document Name",
          "paragraph_index": 0,
          "answer_start": 307,
          "start": 307,
          "end": 343
        },
        {
          "text": "Distributor",
          "clause_type": "Parties",
          "qa_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 625,
          "start": 625,
          "end": 636
        },
        {
          "text": "Google",
          "clause_type": "Parties",
          "qa_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 644,
          "start": 644,
          "end": 650
        },
        {
          "text": "Google Inc",
          "clause_type": "Parties",
          "qa_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 644,
          "start": 644,
          "end": 654
        },
        {
          "text": "Whitesmoke Inc.",
          "clause_type": "Parties",
          "qa_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 492,
          "start": 492,
          "end": 507
        },
        {
          "text": "1 August 2011",
          "clause_type": "Effective Date",
          "qa_id": "WHITESMOKE,INC_11_08_2011-EX-10.26-PROMOTION AND DISTRIBUTION AGREEMENT__Effective Date",
          "paragraph_index": 0,
          "answer_start": 430,
          "start": 430,
          "end": 443
        }
      ],
      "type_method": "weak_rule_v1",
      "risk_score_scale": null,
      "law_ref": []
    },
    {
      "record_id": "cuad:ca4dc24929a89667ad2effa4",
      "contract_id": "cuad:ca4dc24929a89667ad2effa4",
      "record_kind": "contract",
      "title": "LohaCompanyltd_20191209_F-1_EX-10.16_11917878_EX-10.16_Supply Agreement",
      "type": "其他",
      "original_type": "SUPPLY CONTRACT",
      "risk_score": null,
      "source": {
        "dataset": "CUAD",
        "path": "data/raw/cuad/data.zip",
        "record_id": "LohaCompanyltd_20191209_F-1_EX-10.16_11917878_EX-10.16_Supply Agreement",
        "split": "test",
        "upstream_url": "https://github.com/TheAtticusProject/cuad",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_verification_url": "https://www.atticusprojectai.org/legal/",
        "archive_member": "CUADv1.json",
        "annotation_origin": "expert_annotated",
        "dataset_version": "aok_v1.0"
      },
      "text": "Exhibit 10.16 SUPPLY CONTRACT Contract No: Date: The buyer/End-User: Shenzhen LOHAS Supply Chain Management Co., Ltd. ADD: Tel No. : Fax No. : The seller: ADD: The Contract is concluded and signed by the Buyer and Seller on , in Hong Kong. 1. General provisions 1.1 This is a framework agreement, the terms and conditions are applied to all purchase orders which signed by this agreement (hereinafter referred to as the \"order\"). 1.2 If the provisions of the agreement are inconsistent with the order, the order shall prevail. Not stated in order content will be subject to the provisions of agreement. Any modification, supplementary, give up should been written records, only to be valid by buyers and sellers authorized representative signature and confirmation, otherwise will be deemed invalid. 2. The agreement and order 2.1 During the validity term of this agreement, The buyer entrust SHENZHEN YICHANGTAI IMPORT AND EXPORT TRADE CO., LTD or SHENZHEN LEHEYUAN TRADING CO, LTD (hereinafter referred to as the \"entrusted party\" or \"YICHANGTAI\" or \"LEHEYUAN\"), to purchase the products specified in this agreement from the seller in the form of orders. 2.2 The seller shall be confirmed within three working days after receipt of order. If the seller finds order is not acceptable or need to modify, should note entrusted party in two working days after receipt of the order, If the seller did not confirm orders in time or notice not accept orders or modifications, the seller is deemed to have been accepted the order. The orders become effective once the seller accepts, any party shall not unilaterally cancel the order before the two sides agreed . 2.3 If the seller puts forward amendments or not accept orders, the seller shall be in the form of a written notice to entrusted party, entrusted party accept the modified by written consent, the modified orders to be taken effect. 2.4 Seller's note, only the buyer entrust the entrusted party issued orders, the product delivery and payment has the force of law.\n\n1\n\nSource: LOHA CO. LTD., F-1, 12/9/2019\n\n\n\n\n\n3. GOODS AND COUNTRY OF ORIGIN: 4. Specific order: The products quantity, unit price, specifications, delivery time and transportation, specific content shall be subject to the purchase order issued by entrusted party which is commissioned the buyer. 5. PACKING: To be packed in new strong wooden case(s) /carton(s), suitable for long distance transportation and for the change of climate, well protected against rough handling, mo",
      "excerpt_is_partial": true,
      "excerpt_start": 0,
      "excerpt_end": 2500,
      "clauses": [
        {
          "text": "SUPPLY CONTRACT",
          "clause_type": "Document Name",
          "qa_id": "LohaCompanyltd_20191209_F-1_EX-10.16_11917878_EX-10.16_Supply Agreement__Document Name",
          "paragraph_index": 0,
          "answer_start": 14,
          "start": 14,
          "end": 29
        },
        {
          "text": "The seller:",
          "clause_type": "Parties",
          "qa_id": "LohaCompanyltd_20191209_F-1_EX-10.16_11917878_EX-10.16_Supply Agreement__Parties",
          "paragraph_index": 0,
          "answer_start": 143,
          "start": 143,
          "end": 154
        },
        {
          "text": "The buyer/End-User: Shenzhen LOHAS Supply Chain Management Co., Ltd.",
          "clause_type": "Parties",
          "qa_id": "LohaCompanyltd_20191209_F-1_EX-10.16_11917878_EX-10.16_Supply Agreement__Parties",
          "paragraph_index": 0,
          "answer_start": 49,
          "start": 49,
          "end": 117
        }
      ],
      "type_method": "weak_rule_v1",
      "risk_score_scale": null,
      "law_ref": []
    },
    {
      "record_id": "cuad:99dea8d7575fd353d983eeee",
      "contract_id": "cuad:99dea8d7575fd353d983eeee",
      "record_kind": "contract",
      "title": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT",
      "type": "其他",
      "original_type": "WEB SITE HOSTING AGREEMENT",
      "risk_score": null,
      "source": {
        "dataset": "CUAD",
        "path": "data/raw/cuad/data.zip",
        "record_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT",
        "split": "test",
        "upstream_url": "https://github.com/TheAtticusProject/cuad",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_verification_url": "https://www.atticusprojectai.org/legal/",
        "archive_member": "CUADv1.json",
        "annotation_origin": "expert_annotated",
        "dataset_version": "aok_v1.0"
      },
      "text": "1                                                                     Exhibit 10.3\n\nI-on. (LOGO) www.i-on.com 561.394.9484 o 561.394-9773 fax 1733 avenida del sol, boca raton, florida, 33432\n\nWEB SITE HOSTING AGREEMENT\n\nThis WEB SITE HOSTING AGREEMENT (\"this Agreement\") is entered into this 6th day of April, 1999 by and between Centrack International, a Florida corporation (\"the Customer\"), and i-on interactive, a Florida corporation (\"i-on\").\n\nDEFINITIONS\n\nAs used in this Agreement, the term \"Web site\" shall mean a computer system intended to be accessed through the World Wide Web segment of the Internet, including software and content intended to be viewed and/or operated upon by persons accessing the computer system via the Internet. A Web site may exist on a single computer system with other Web sites.\n\nThe term \"Hosted Site\" shall mean the Web site of the Customer that is hosted by i-on under the terms and conditions of this Agreement.\n\nThe term \"Hosting Computer\" shall mean the computer system and related equipment on which the Hosted Site exists.\n\nSERVICES PROVIDED TO THE CUSTOMER\n\ni-on will maintain the operation of the Hosted Site continuously, twenty-four (24) hours per day, seven (7) days per week, including holidays, with the exception of reasonable hardware and software maintenance that must be performed on the Hosting Computer and/or the Hosted Site. i-on will use best efforts to schedule and perform such maintenance between the hours of 8pm and 8am Eastern Standard Time on weekdays, or during weekends.\n\nUnder this Agreement, i-on will provide the following limited services for the Hosted Site:\n\n      1. connectivity to the Internet via a T1 (that may be shared by other             Web sites) to a leading Internet backbone access provider such as             UUNET, and reasonable efforts to maintain such connectivity with the             phone company and the Internet backbone access provider;\n\n      2. use of the Hosting Computer (that may be shared by other Web sites)             as described in this Agreement and maintenance required to keep such             Hosting Computer in good working order;\n\n      3. physical space for the Hosting Computer at a facility that maintains             proper environmental conditions in the area(s) where the Hosting             Computer is located and maintains reasonable efforts to prevent             unauthorized access to the physical location of the Hosting             Computer;\n\n      4. an emergency",
      "excerpt_is_partial": true,
      "excerpt_start": 0,
      "excerpt_end": 2500,
      "clauses": [
        {
          "text": "WEB SITE HOSTING AGREEMENT",
          "clause_type": "Document Name",
          "qa_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT__Document Name",
          "paragraph_index": 0,
          "answer_start": 225,
          "start": 225,
          "end": 251
        },
        {
          "text": "Centrack International",
          "clause_type": "Parties",
          "qa_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 330,
          "start": 330,
          "end": 352
        },
        {
          "text": "the Customer",
          "clause_type": "Parties",
          "qa_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 378,
          "start": 378,
          "end": 390
        },
        {
          "text": "i-on",
          "clause_type": "Parties",
          "qa_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 101,
          "start": 101,
          "end": 105
        },
        {
          "text": "i-on interactive",
          "clause_type": "Parties",
          "qa_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 398,
          "start": 398,
          "end": 414
        },
        {
          "text": "6th day of April, 1999",
          "clause_type": "Agreement Date",
          "qa_id": "CENTRACKINTERNATIONALINC_10_29_1999-EX-10.3-WEB SITE HOSTING AGREEMENT__Agreement Date",
          "paragraph_index": 0,
          "answer_start": 292,
          "start": 292,
          "end": 314
        }
      ],
      "type_method": "weak_rule_v1",
      "risk_score_scale": null,
      "law_ref": []
    },
    {
      "record_id": "cuad:644b67c819fbca9cf43283b0",
      "contract_id": "cuad:644b67c819fbca9cf43283b0",
      "record_kind": "contract",
      "title": "NELNETINC_04_08_2020-EX-1-JOINT FILING AGREEMENT",
      "type": "其他",
      "original_type": "JOINT FILING AGREEMENT",
      "risk_score": null,
      "source": {
        "dataset": "CUAD",
        "path": "data/raw/cuad/data.zip",
        "record_id": "NELNETINC_04_08_2020-EX-1-JOINT FILING AGREEMENT",
        "split": "train",
        "upstream_url": "https://github.com/TheAtticusProject/cuad",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_verification_url": "https://www.atticusprojectai.org/legal/",
        "archive_member": "CUADv1.json",
        "annotation_origin": "expert_annotated",
        "dataset_version": "aok_v1.0"
      },
      "text": "Exhibit 1\n\nJOINT FILING AGREEMENT\n\nThe undersigned hereby agree to jointly prepare and file with the applicable regulatory authorities this Schedule 13G or Schedule 13D and any future amendments thereto reporting each of the undersigned's ownership of securities of the issuer named herein, and hereby affirm that such Schedule 13G or Schedule 13D is being filed on behalf of each of the undersigned pursuant to and in accordance with the provisions of Rule 13d-1(k) under the Securities Exchange Act of 1934. The undersigned acknowledge that each shall be responsible for the timely filing of such amendments, and for the completeness and accuracy of the information concerning her or it contained therein, but shall not be responsible for the completeness and accuracy of the information concerning the other, except to the extent that she or it knows or has reason to believe that such information is inaccurate.\n\nDated: March 27, 2020.\n\n/s/ Shelby J. Butterfield Shelby J. Butterfield\n\nBUTTERFIELD FAMILY TRUST\n\nBy: /s/ Shelby J. Butterfield Shelby J. Butterfield Co-Trustee\n\n1",
      "excerpt_is_partial": false,
      "excerpt_start": 0,
      "excerpt_end": 1081,
      "clauses": [
        {
          "text": "JOINT FILING AGREEMENT",
          "clause_type": "Document Name",
          "qa_id": "NELNETINC_04_08_2020-EX-1-JOINT FILING AGREEMENT__Document Name",
          "paragraph_index": 0,
          "answer_start": 11,
          "start": 11,
          "end": 33
        },
        {
          "text": "Co-Trustee",
          "clause_type": "Parties",
          "qa_id": "NELNETINC_04_08_2020-EX-1-JOINT FILING AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 1068,
          "start": 1068,
          "end": 1078
        },
        {
          "text": "Shelby J. Butterfield",
          "clause_type": "Parties",
          "qa_id": "NELNETINC_04_08_2020-EX-1-JOINT FILING AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 945,
          "start": 945,
          "end": 966
        },
        {
          "text": "March 27, 2020.",
          "clause_type": "Agreement Date",
          "qa_id": "NELNETINC_04_08_2020-EX-1-JOINT FILING AGREEMENT__Agreement Date",
          "paragraph_index": 0,
          "answer_start": 924,
          "start": 924,
          "end": 939
        }
      ],
      "type_method": "weak_rule_v1",
      "risk_score_scale": null,
      "law_ref": []
    },
    {
      "record_id": "cuad:2d790a4a4132cc53b6bf4532",
      "contract_id": "cuad:2d790a4a4132cc53b6bf4532",
      "record_kind": "contract",
      "title": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT",
      "type": "其他",
      "original_type": "ENDORSEMENT AGREEMENT",
      "risk_score": null,
      "source": {
        "dataset": "CUAD",
        "path": "data/raw/cuad/data.zip",
        "record_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT",
        "split": "train",
        "upstream_url": "https://github.com/TheAtticusProject/cuad",
        "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_verification_url": "https://www.atticusprojectai.org/legal/",
        "archive_member": "CUADv1.json",
        "annotation_origin": "expert_annotated",
        "dataset_version": "aok_v1.0"
      },
      "text": "REDACTED COPY\n\nCONFIDENTIAL TREATMENT REQUESTED\n\nCONFIDENTIAL PORTIONS OF THIS\n\nDOCUMENT HAVE BEEN REDACTED\n\nAND HAVE BEEN SEPARATELY\n\nFILED WITH THE COMMISSION\n\n  1\n\n\n\n\n\nENDORSEMENT AGREEMENT\n\nThis Agreement is entered into on January 13, 2005 between professional golfer, TOM WATSON, (hereinafter referred to as \"CONSULTANT\") and ADAMS GOLF, LTD. (hereinafter referred to as \"ADAMS GOLF\").\n\nWITNESSETH\n\nWHEREAS, ADAMS GOLF desires to obtain the right to use the name, likeness and ENDORSEMENT of CONSULTANT in connection with the advertisement and promotion of ADAMS GOLF'S PRODUCT;\n\nNOW THEREFORE, in consideration of the mutual covenants contained herein and other good and valuable consideration, the receipt and sufficiency of which is hereby acknowledged, the parties agree as follows:\n\nCONTRACT PERIOD\n\n1.   TERM OF CONTRACT\n\nThe Term of this Agreement shall be for a period of [* ****] years and [*****] months commencing the 1st day of September 2004 and terminating the [*****] day of [*****].\n\n2.   DEFINITIONS\n\nAs used in this Agreement, the following terms shall be defined as set forth below:\n\n    A. CONSULTANT'S \"ENDORSEMENT\" means the right to use the CONSULTANT'S name, fame, nickname, autograph, voice, facsimile, signature, photograph, likeness, and image in connection with the marketing, advertising, promotion and sale of ADAMS GOLF'S PRODUCT.\n\nB.\"PRODUCT\" shall mean all golf clubs including, but not limited to, metal woods,  drivers, fairway woods, irons, iron- woods, utility clubs, wedges, and putters, bags, and headwear.   C.\"MANDATORY PRODUCTS\" shall mean the following ADAMS GOLF PRODUCTS  that CONSULTANT must exclusively play/use in all Champions/Senior Professional Golf Association (SPGA) and Professional Golf Association (PGA) events at all times:\n\n[***** ]  Confidential Material redacted and filed separately with the Commission.   2\n\n\n\n\n\n  1.[*****] 2.Sufficient [*****] to maintain total minimum of [*****] ADAMS GOLF  [*****] (includes [*****])[*****] at all times 3.[*****] 4.[*****] (CONSULTANT may continue to place the [*****] logo on the [*****] consistent with historical practice.)\n\nD. \"CONTRACT TERRITORY\" shall mean the entire world.\n\nCONSULTANT'S OBLIGATIONS\n\n3.   CONSULTANT'S ENDORSEMENT\n\nCONSULTANT hereby gives and grants to ADAMS GOLF the exclusive right and license to use CONSULTANT'S ENDORSEMENT in connection with the manufacture, sale, distribution, advertising and promotion of PRODUCT in the CONTRACT TERRITORY.   4. EXCLUSIVITY OF EN",
      "excerpt_is_partial": true,
      "excerpt_start": 0,
      "excerpt_end": 2500,
      "clauses": [
        {
          "text": "ENDORSEMENT AGREEMENT",
          "clause_type": "Document Name",
          "qa_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT__Document Name",
          "paragraph_index": 0,
          "answer_start": 171,
          "start": 171,
          "end": 192
        },
        {
          "text": "ADAMS GOLF",
          "clause_type": "Parties",
          "qa_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 332,
          "start": 332,
          "end": 342
        },
        {
          "text": "CONSULTANT",
          "clause_type": "Parties",
          "qa_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 315,
          "start": 315,
          "end": 325
        },
        {
          "text": "TOM WATSON",
          "clause_type": "Parties",
          "qa_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 274,
          "start": 274,
          "end": 284
        },
        {
          "text": "ADAMS GOLF, LTD.",
          "clause_type": "Parties",
          "qa_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT__Parties",
          "paragraph_index": 0,
          "answer_start": 332,
          "start": 332,
          "end": 348
        },
        {
          "text": "January 13, 2005",
          "clause_type": "Agreement Date",
          "qa_id": "ADAMSGOLFINC_03_21_2005-EX-10.17-ENDORSEMENT AGREEMENT__Agreement Date",
          "paragraph_index": 0,
          "answer_start": 228,
          "start": 228,
          "end": 244
        }
      ],
      "type_method": "weak_rule_v1",
      "risk_score_scale": null,
      "law_ref": []
    }
  ],
  "clause_samples": [
    {
      "record_id": "ccl-drr:train:224:1",
      "record_kind": "contract_clause",
      "contract_id": null,
      "type": "其他",
      "original_type": "劳动/用工类合同",
      "type_method": "weak_rule_v1",
      "text": "乙方在本单位工作每满一年，甲方将根据其表现酌情支付相当于一个月工资的经济补偿；工作六个月以上不满一年的，按一年计算；不满六个月的，支付半个月工资的经济补偿。若乙方离职前十二个月平均工资高于当地上年度职工月平均工资三倍的，补偿标准可参照该三倍数额确定，具体补偿年限和金额由甲方根据实际情况决定。",
      "clauses": [
        {
          "text": "乙方在本单位工作每满一年，甲方将根据其表现酌情支付相当于一个月工资的经济补偿；工作六个月以上不满一年的，按一年计算；不满六个月的，支付半个月工资的经济补偿。若乙方离职前十二个月平均工资高于当地上年度职工月平均工资三倍的，补偿标准可参照该三倍数额确定，具体补偿年限和金额由甲方根据实际情况决定。",
          "clause_type": "模糊不清",
          "start": 0,
          "end": 146
        }
      ],
      "risk_score": 2,
      "risk_score_scale": {
        "minimum": 0,
        "maximum": 4,
        "meaning": "upstream sum of two role scores"
      },
      "law_ref": [
        "《中华人民共和国劳动合同法(2012修正)》第四十七条：【经济补偿的计算】经济补偿按劳动者在本单位工作的年限，每满一年支付一个月工资的标准向劳动者支付。六个月以上不满一年的，按一年计算；不满六个月的，向劳动者支付半个月工资的经济补偿。 劳动者月工资高于用人单位所在直辖市、设区的市级人民政府公布的本地区上年度职工月平均工资三倍的，向其支付经济补偿的标准按职工月平均工资三倍的数额支付，向其支付经济补偿的年限最高不超过十二年。 本条所称月工资是指劳动者在劳动合同解除或者终止前十二个月的平均工资"
      ],
      "source": {
        "dataset": "CCL-DRR",
        "path": "data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/train.json",
        "record_id": 224,
        "split": "train",
        "upstream_url": "https://github.com/im1129/CCL-DRR",
        "license": "MIT",
        "license_url": "https://opensource.org/license/mit",
        "variation_id": 1,
        "text_origin": "upstream_generated_clause",
        "annotation_origin": "upstream_dual_role_annotation"
      },
      "annotation": {
        "id": 224,
        "variation_id": 1,
        "analysis": {
          "甲方": {
            "risk_level": "中",
            "reason": "条款中使用了“酌情支付”“根据实际情况决定”等模糊表述，虽赋予甲方一定自主权，但可能被认定为规避法定经济补偿义务，存在被劳动仲裁或法院否定的风险，属于执行中的不确定性风险。"
          },
          "乙方": {
            "risk_level": "中",
            "reason": "经济补偿的标准和年限表述不清，“酌情”“决定”等措辞导致乙方无法明确预期应得补偿，易引发争议，损害其依法获得足额经济补偿的权利，构成权利实现的不确定性风险。"
          }
        },
        "label": "模糊不清",
        "summary": "该条款整体存在表述模糊、权责不明的问题，虽未直接违反《劳动合同法》第四十七条的强制性规定，但通过弹性措辞弱化了乙方的法定补偿权益，增加了双方履约争议的可能性。建议明确经济补偿的计算方式、基数和年限，删除“酌情”“决定”等不确定用语，确保与法律规定一致，以降低法律风险。"
      }
    },
    {
      "record_id": "ccl-drr:train:188:1",
      "record_kind": "contract_clause",
      "contract_id": null,
      "type": "其他",
      "original_type": "劳动/用工类合同",
      "type_method": "weak_rule_v1",
      "text": "甲方因经营调整需要裁减人员时，应依法履行相关程序。若乙方被纳入裁员范围，甲方可根据实际情况优先考虑留用符合法定优先条件的员工，并在六个月内重新招聘时通知被裁减人员。但具体裁员标准、优先留用的认定程序及复职通知方式由甲方视经营状况自行决定，乙方对此表示理解并接受。",
      "clauses": [
        {
          "text": "甲方因经营调整需要裁减人员时，应依法履行相关程序。若乙方被纳入裁员范围，甲方可根据实际情况优先考虑留用符合法定优先条件的员工，并在六个月内重新招聘时通知被裁减人员。但具体裁员标准、优先留用的认定程序及复职通知方式由甲方视经营状况自行决定，乙方对此表示理解并接受。",
          "clause_type": "模糊不清",
          "start": 0,
          "end": 131
        }
      ],
      "risk_score": 2,
      "risk_score_scale": {
        "minimum": 0,
        "maximum": 4,
        "meaning": "upstream sum of two role scores"
      },
      "law_ref": [
        "《中华人民共和国劳动合同法(2012修正)》第四十一条：【经济性裁员】有下列情形之一，需要裁减人员二十人以上或者裁减不足二十人但占企业职工总数百分之十以上的，用人单位提前三十日向工会或者全体职工说明情况，听取工会或者职工的意见后，裁减人员方案经向劳动行政部门报告，可以裁减人员： （一）依照企业破产法规定进行重整的； （二）生产经营发生严重困难的； （三）企业转产、重大技术革新或者经营方式调整，经变更劳动合同后，仍需裁减人员的； （四）其他因劳动合同订立时所依据的客观经济情况发生重大变化，致使劳动合同无法履行的。 裁减人员时，应当优先留用下列人员： （一）与本单位订立较长期限的固定期限劳动合同的； （二）与本单位订立无固定期限劳动合同的； （三）家庭无其他就业人员，有需要扶养的老人或者未成年人的。 用人单位依照本条第一款规定裁减人员，在六个月内重新招用人员的，应当通知被裁减的人员，并在同等条件下优先招用被裁减的人员"
      ],
      "source": {
        "dataset": "CCL-DRR",
        "path": "data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/train.json",
        "record_id": 188,
        "split": "train",
        "upstream_url": "https://github.com/im1129/CCL-DRR",
        "license": "MIT",
        "license_url": "https://opensource.org/license/mit",
        "variation_id": 1,
        "text_origin": "upstream_generated_clause",
        "annotation_origin": "upstream_dual_role_annotation"
      },
      "annotation": {
        "id": 188,
        "variation_id": 1,
        "analysis": {
          "甲方": {
            "risk_level": "中",
            "reason": "条款引用了经济性裁员的法律背景，但将‘优先留用’和‘优先招用’等法定程序的执行标准交由用人单位单方决定，存在解释空间过大的问题，可能被认定为未充分保障劳动者权益，引发劳动争议或监管部门关注，构成中等合规风险。"
          },
          "乙方": {
            "risk_level": "中",
            "reason": "条款对乙方是否属于优先留用对象、复职通知的具体方式等关键权利缺乏明确保障，表述模糊导致其在裁员过程中权利实现具有不确定性，影响法定权益的实际落实，存在执行层面的中等风险。"
          }
        },
        "label": "模糊不清",
        "summary": "该条款虽基于《劳动合同法》第四十一条设定背景，但关键内容如优先留用标准、复职通知机制等表述模糊，赋予甲方过大自由裁量权，可能导致乙方合法权益难以有效保障，整体构成中等法律与合规风险。建议明确优先留用的具体评判标准、建立书面通知义务及申诉机制，确保程序公正透明，符合法律规定。"
      }
    }
  ],
  "law_samples": [
    {
      "record_id": "ccl-law:0",
      "record_kind": "law",
      "contract_id": null,
      "type": "其他",
      "original_type": "",
      "type_method": "not_applicable",
      "text": "　为了保护专利权人的合法权益，鼓励发明创造，推动发明创造的应用，提高创新能力，促进科学技术进步和经济社会发展，制定本法",
      "clauses": [],
      "risk_score": null,
      "risk_score_scale": null,
      "law_ref": [
        {
          "law_title": "中华人民共和国专利法(2020修正)",
          "article_number": "第一条"
        }
      ],
      "source": {
        "dataset": "CCL-DRR",
        "path": "data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/candidate_law_4327.json",
        "record_id": 0,
        "split": null,
        "upstream_url": "https://github.com/im1129/CCL-DRR",
        "license": "MIT",
        "license_url": "https://opensource.org/license/mit"
      },
      "raw_fields": {
        "id": 0,
        "law_title": "中华人民共和国专利法(2020修正)",
        "article_number": "第一条",
        "article_content": "　为了保护专利权人的合法权益，鼓励发明创造，推动发明创造的应用，提高创新能力，促进科学技术进步和经济社会发展，制定本法"
      }
    },
    {
      "record_id": "ccl-law:1",
      "record_kind": "law",
      "contract_id": null,
      "type": "其他",
      "original_type": "",
      "type_method": "not_applicable",
      "text": "　本法所称的发明创造是指发明、实用新型和外观设计。 　　发明，是指对产品、方法或者其改进所提出的新的技术方案。 　　实用新型，是指对产品的形状、构造或者其结合所提出的适于实用的新的技术方案。 　　外观设计，是指对产品的整体或者局部的形状、图案或者其结合以及色彩与形状、图案的结合所作出的富有美感并适于工业应用的新设计",
      "clauses": [],
      "risk_score": null,
      "risk_score_scale": null,
      "law_ref": [
        {
          "law_title": "中华人民共和国专利法(2020修正)",
          "article_number": "第二条"
        }
      ],
      "source": {
        "dataset": "CCL-DRR",
        "path": "data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/candidate_law_4327.json",
        "record_id": 1,
        "split": null,
        "upstream_url": "https://github.com/im1129/CCL-DRR",
        "license": "MIT",
        "license_url": "https://opensource.org/license/mit"
      },
      "raw_fields": {
        "id": 1,
        "law_title": "中华人民共和国专利法(2020修正)",
        "article_number": "第二条",
        "article_content": "　本法所称的发明创造是指发明、实用新型和外观设计。 　　发明，是指对产品、方法或者其改进所提出的新的技术方案。 　　实用新型，是指对产品的形状、构造或者其结合所提出的适于实用的新的技术方案。 　　外观设计，是指对产品的整体或者局部的形状、图案或者其结合以及色彩与形状、图案的结合所作出的富有美感并适于工业应用的新设计"
      }
    }
  ],
  "agent_stub_state": {
    "mode": "offline_stub",
    "extraction_result": {
      "status": "stub",
      "clauses": [],
      "message": "待 W2 实现条款抽取；本次未抽取条款。"
    },
    "compliance_result": {
      "status": "stub",
      "findings": [],
      "risk_score": null,
      "law_ref": [],
      "message": "待 W2 实现合规校验；本次未评估风险或检索法条。"
    },
    "report_result": {
      "status": "stub",
      "markdown": null,
      "message": "待 W2 实现报告生成；本次未生成合规报告。"
    },
    "events": [
      "supervisor",
      "clause_extractor",
      "compliance_checker",
      "report_generator"
    ]
  },
  "source_dataset_kind_counts": {
    "CUAD": {
      "contract": 510
    },
    "CCL-DRR": {
      "contract_clause": 9716,
      "law": 4327
    },
    "china-law-mcp": {
      "law": 26196
    },
    "xingzheng-susongfa-case-index": {
      "case": 417
    }
  }
};
