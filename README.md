# Student Performance Analysis System

A Python-based desktop application for managing student records and analysing academic performance. The application uses a MySQL database for storing student information and provides a graphical interface built with Tkinter.

It helps teachers and administrators manage students across different branches and classes, track examination marks, and understand overall academic performance through statistical analysis.

## Features

### 1. Dashboard
- Overview of total students.
- Class and branch information.
- Quick access to student records and statistical analysis.

### 2. Student Management
- Add, edit, and delete student records.
- Store enrollment number, student name, mid-semester marks, and end-semester marks.
- Search students easily.
- Sort records by marks, total, percentage, enrollment number, and name.
- Filter students by branch and class.

### 3. Branch and Class Management
- Add, edit, and delete branches.
- Create multiple classes under different branches.
- Organise students according to their respective branches and classes.
- View class-wise student performance.

### 4. Statistical Analysis

The application provides several statistical measures to understand academic performance, including:

- Mean (average marks).
- Median (middle value).
- Mode (most frequently occurring marks).
- Highest and lowest marks.
- Range (difference between highest and lowest marks).
- Quartiles and interquartile range.
- Variance and standard deviation.
- Mean absolute deviation.
- Mid-semester and end-semester averages.
- Student improvement and decline analysis.
- Best and lowest improvement.
- Class performance comparisons.

### 5. Individual Student Analysis
- View an individual student's performance.
- Compare mid-semester and end-semester results.
- Check improvement or decline.
- View class rank and other performance statistics.

### 6. Import Students
- Import student records using CSV files.
- Supports Excel files (`.xlsx` and `.xlsm`) when `openpyxl` is installed.
- Preview and validate records before importing.
- Existing enrollment numbers are skipped to avoid overwriting records.
- Download a CSV template for easy data preparation.

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Tkinter | Graphical User Interface |
| MySQL | Database management |
| MySQL Connector | Python–MySQL connectivity |
| CSV | Student data import |
| OpenPyXL | Optional Excel file support |

## Database Structure

The application uses a MySQL database named `StudentAnalysis`.

Main tables:

- **Branches** – Stores branch information.
- **Classes** – Stores classes linked to their respective branches.
- **StudentData** – Stores student details, marks, and class association.

### Marks Distribution

| Examination | Maximum Marks |
|---|---:|
| Mid-Semester | 30 |
| End-Semester | 70 |
| Total | 100 |

## Installation and Setup

### Requirements

- Python 3.x
- MySQL Server
- MySQL Connector for Python

### Step 1: Clone the Repository

```bash
git clone https://github.com/vmchokshi/Student-analysis-system.git
```

Move into the project directory:

```bash
cd Student-analysis-system.git
```

### Step 2: Install Dependencies

```bash
pip install mysql-connector-python
```

For Excel import support:

```bash
pip install openpyxl
```

### Step 3: Configure MySQL

Make sure your MySQL server is running.

Update the database connection settings in the Python source file according to your local MySQL configuration.

Do not upload your actual database password or other private credentials to GitHub.

### Step 4: Run the Application

```bash
python student_analysis_gui_v10.py
```

## CSV Import Format

The CSV file must contain the following column headers:

| Column | Description |
|---|---|
| Enrollment Number | Unique student enrollment number |
| Student Name | Full name of the student |
| Mid-Sem Marks | Marks out of 30 |
| End-Sem Marks | Marks out of 70 |
| Branch | Existing branch name |
| Class | Existing class name |

**Important:** Create the required branch and class in the application before importing students.

## Project Structure

```text
Student-Performance-Analysis/
│
├── student_analysis_gui_v10.py
├── README.md
└── .gitignore

