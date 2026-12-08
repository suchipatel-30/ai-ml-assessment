#!/usr/bin/env bash
# Runs every part of the deliverable from scratch. Usage: bash run_all.sh
set -e
cd "$(dirname "$0")"
echo "##### 1. Foundations #####"
python 01_foundations/vectors_and_metrics.py
python 01_foundations/text_representations.py
echo "##### 2. Project 1: Email priority #####"
(cd 02_email_priority && python generate_data.py && python train.py && python predict.py)
echo "##### 3. Project 2: Customer segmentation #####"
(cd 03_customer_segmentation && python generate_data.py && python segment.py)
echo "##### 4. Similarity demo #####"
(cd 04_similarity_demo && python similarity_demo.py && python similarity_demo.py --strict >/dev/null)
echo "All done. See */reports/ for outputs."
