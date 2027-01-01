
import streamlit as st
import pandas as pd
import sqlite3
import os
from datetime import datetime, date, timedelta
from supabase import create_client

# ==========================================
# 1. APP CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="ClosePilot",
    page_icon="◈",
    layout="wide"
)

LOCAL_DB = "closepilot.db"


# ==========================================
# 2. SUPABASE CONNECTION
# ==========================================

@st.cache_resource
def get_supabase():

    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]

    return create_client(url, key)


supabase = get_supabase()


# ==========================================
# 3. DATABASE FUNCTIONS
# ==========================================

def get_exceptions():

    response = (
        supabase.table("exceptions")
        .select("*")
        .order("id", desc=True)
        .execute()
    )

    return pd.DataFrame(response.data)


def get_activity():

    response = (
        supabase.table("activity")
        .select("*")
        .order("id", desc=True)
        .execute()
    )

    return pd.DataFrame(response.data)


def log_activity(exception_id, action, details):

    supabase.table("activity").insert({
        "exception_id": exception_id,
        "action": action,
        "details": details,
        "timestamp": datetime.now().isoformat()
    }).execute()


# ==========================================
# 4. CREATE EXCEPTION
# ==========================================

def create_exception(
    title, category, amount, owner,
    status, due_date, description
):

    response = supabase.table("exceptions").insert({
        "title": title.strip(),
        "category": category,
        "amount": amount,
        "owner": owner.strip(),
        "status": status,
        "due_date": str(due_date),
        "description": description.strip()
    }).execute()

    new_id = response.data[0]["id"]

    log_activity(
        new_id,
        "Created",
        f"Created exception: {title}"
    )


# ==========================================
# 5. UPDATE EXCEPTION
# ==========================================

def update_exception(
    exception_id, title, category, amount,
    owner, status, due_date, description
):

    supabase.table("exceptions").update({
        "title": title.strip(),
        "category": category,
        "amount": amount,
        "owner": owner.strip(),
        "status": status,
        "due_date": str(due_date),
        "description": description.strip()
    }).eq("id", exception_id).execute()

    log_activity(
        exception_id,
        "Updated",
        f"Updated exception: {title}"
    )


# ==========================================
# 6. DELETE EXCEPTION
# ==========================================

def delete_exception(exception_id):

    supabase.table("exceptions").delete().eq(
        "id", exception_id
    ).execute()

    log_activity(
        exception_id,
        "Deleted",
        f"Deleted exception #{exception_id}"
    )


# ==========================================
# 7. IMPORT OLD LOCAL RECORDS
# ==========================================

def import_local_records():

    if not os.path.exists(LOCAL_DB):
        return 0, "Local database was not found."

    conn = sqlite3.connect(LOCAL_DB)
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute(
            "SELECT * FROM exceptions"
        ).fetchall()
    except sqlite3.Error:
        conn.close()
        return 0, "Could not read the local database."

    conn.close()

    remote = get_exceptions()

    imported = 0
    skipped = 0

    for row in rows:

        record = dict(row)

        title = record.get("title") or ""
        category = record.get("category") or ""
        amount = float(record.get("amount") or 0)
        owner = record.get("owner") or ""
        status = record.get("status") or "Open"
        due_date = record.get("due_date")
        description = record.get("description") or ""

        # Avoid importing the same complete record twice
        already_exists = False

        if not remote.empty:

            for _, existing in remote.iterrows():

                same = (
                    str(existing.get("title") or "") == title
                    and str(existing.get("category") or "") == category
                    and round(float(existing.get("amount") or 0), 2)
                        == round(amount, 2)
                    and str(existing.get("owner") or "") == owner
                    and str(existing.get("status") or "") == status
                    and str(existing.get("due_date") or "") == str(due_date or "")
                    and str(existing.get("description") or "") == description
                )

                if same:
                    already_exists = True
                    break

        if already_exists:
            skipped += 1
            continue

        supabase.table("exceptions").insert({
            "title": title,
            "category": category,
            "amount": amount,
            "owner": owner,
            "status": status,
            "due_date": due_date,
            "description": description,
            "created_at": record.get("created_at") or datetime.now().isoformat()
        }).execute()

        imported += 1

    return imported, f"{skipped} existing record(s) skipped."


# ==========================================
# 8. DUPLICATE CLEANUP
# ==========================================

def clean_duplicates():

    df = get_exceptions()

    if df.empty:
        return 0

    df = df.sort_values("id")

    seen = set()
    duplicate_ids = []

    for _, row in df.iterrows():

        key = (
            str(row.get("title") or "").strip().lower(),
            str(row.get("category") or "").strip().lower(),
            round(float(row.get("amount") or 0), 2)
        )

        if key in seen:
            duplicate_ids.append(int(row["id"]))
        else:
            seen.add(key)

    if duplicate_ids:

        # Delete in batches
        for start in range(0, len(duplicate_ids), 100):
            batch = duplicate_ids[start:start + 100]

            supabase.table("exceptions").delete().in_(
                "id", batch
            ).execute()

            for record_id in batch:
                log_activity(
                    record_id,
                    "Duplicate cleanup",
                    f"Removed duplicate exception #{record_id}"
                )

    return len(duplicate_ids)


# ==========================================
# 9. DESIGN
# ==========================================

st.markdown("""
<style>
.stApp {
    background-color: #f6f8fb;
}

h1, h2, h3 {
    color: #172b4d;
}

div[data-testid="stMetric"] {
    background-color: white;
    border: 1px solid #e5eaf1;
    padding: 18px;
    border-radius: 12px;
}

div.stButton > button {
    border-radius: 8px;
    font-weight: 600;
}

section[data-testid="stSidebar"] {
    background-color: #172b4d;
}

section[data-testid="stSidebar"] * {
    color: white;
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# 10. SIDEBAR
# ==========================================

st.sidebar.title("◈ ClosePilot")
st.sidebar.caption("Finance Month-End Control Desk")
st.sidebar.divider()

page = st.sidebar.radio(
    "NAVIGATION",
    [
        "Overview",
        "Exceptions",
        "Create Exception",
        "Activity Log",
        "Reports"
    ]
)

st.sidebar.divider()
st.sidebar.caption("Online Database: Supabase")


# ==========================================
# 11. LOAD DATA
# ==========================================

try:
    data = get_exceptions()

    if not data.empty:
        data["amount"] = pd.to_numeric(
            data["amount"], errors="coerce"
        ).fillna(0)

except Exception as e:
    st.error("Could not connect to Supabase.")
    st.code(str(e))
    st.stop()


# ==========================================
# 12. OVERVIEW
# ==========================================

if page == "Overview":

    st.title("Finance Control Desk")

    st.write(
        "Monitor month-end exceptions, outstanding items "
        "and finance team follow-ups."
    )

    st.divider()

    total = len(data)

    open_count = (
        len(data[data["status"] == "Open"])
        if total else 0
    )

    review_count = (
        len(data[data["status"] == "Under Review"])
        if total else 0
    )

    resolved_count = (
        len(data[data["status"] == "Resolved"])
        if total else 0
    )

    overdue_count = 0

    if total:

        due_dates = pd.to_datetime(
            data["due_date"], errors="coerce"
        )

        overdue_count = len(data[
            (data["status"] != "Resolved") &
            (due_dates.dt.date < date.today())
        ])

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Exceptions", total)
    col2.metric("Open", open_count)
    col3.metric("Under Review", review_count)
    col4.metric("Overdue", overdue_count)

    st.divider()

    col1, col2 = st.columns(2)

    with col1:

        st.subheader("Exception Status")

        if total:
            st.bar_chart(data["status"].value_counts())
        else:
            st.info("No exceptions available.")

    with col2:

        st.subheader("Financial Exposure")

        total_amount = (
            data["amount"].sum() if total else 0
        )

        resolved_amount = (
            data.loc[
                data["status"] == "Resolved",
                "amount"
            ].sum()
            if total else 0
        )

        st.metric(
            "Total Amount Under Tracking",
            f"₹{total_amount:,.2f}"
        )

        st.metric(
            "Resolved Amount",
            f"₹{resolved_amount:,.2f}"
        )

    st.divider()

    st.subheader("Recent Exceptions")

    if total:

        st.dataframe(
            data[[
                "id", "title", "category",
                "amount", "owner", "status", "due_date"
            ]],
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No exceptions yet.")


# ==========================================
# 13. EXCEPTIONS
# ==========================================

elif page == "Exceptions":

    st.title("Exception Register")

    st.write(
        "View, search, edit and manage finance exceptions."
    )

    if data.empty:

        st.info("No exceptions available.")

    else:

        search = st.text_input(
            "Search by title or owner"
        )

        status_options = ["All"] + sorted(
            data["status"].dropna().unique().tolist()
        )

        selected_status = st.selectbox(
            "Filter by status",
            status_options
        )

        filtered = data.copy()

        if search:

            filtered = filtered[
                filtered["title"].str.contains(
                    search, case=False, na=False
                ) |
                filtered["owner"].str.contains(
                    search, case=False, na=False
                )
            ]

        if selected_status != "All":

            filtered = filtered[
                filtered["status"] == selected_status
            ]

        st.dataframe(
            filtered[[
                "id", "title", "category",
                "amount", "owner", "status", "due_date"
            ]],
            use_container_width=True,
            hide_index=True
        )

        st.divider()

        st.subheader("Edit or Delete Exception")

        selected_id = st.selectbox(
            "Select exception ID",
            data["id"].tolist()
        )

        record = data[
            data["id"] == selected_id
        ].iloc[0]

        categories = [
            "Missing receipt",
            "Possible duplicate",
            "Approval pending",
            "Budget issue",
            "Invoice mismatch",
            "Other"
        ]

        current_category = record["category"]

        if current_category not in categories:
            current_category = "Other"

        statuses = [
            "Open",
            "Under Review",
            "Resolved"
        ]

        current_status = record["status"]

        if current_status not in statuses:
            current_status = "Open"

        with st.form("edit_exception_form"):

            edit_title = st.text_input(
                "Title",
                value=str(record["title"] or "")
            )

            edit_category = st.selectbox(
                "Category",
                categories,
                index=categories.index(current_category)
            )

            edit_amount = st.number_input(
                "Amount (₹)",
                min_value=0.0,
                value=float(record["amount"] or 0)
            )

            edit_owner = st.text_input(
                "Owner",
                value=str(record["owner"] or "")
            )

            edit_status = st.selectbox(
                "Status",
                statuses,
                index=statuses.index(current_status)
            )

            try:
                default_due = date.fromisoformat(
                    str(record["due_date"])
                )
            except (ValueError, TypeError):
                default_due = date.today()

            edit_due = st.date_input(
                "Due date",
                value=default_due
            )

            edit_description = st.text_area(
                "Description",
                value=str(record["description"] or "")
            )

            update_button = st.form_submit_button(
                "Save Changes",
                use_container_width=True
            )

        if update_button:

            if not edit_title.strip() or not edit_owner.strip():

                st.error("Title and owner are required.")

            else:

                update_exception(
                    selected_id,
                    edit_title,
                    edit_category,
                    edit_amount,
                    edit_owner,
                    edit_status,
                    edit_due,
                    edit_description
                )

                st.success("Exception updated successfully!")
                st.rerun()

        if st.button("Delete Selected Exception"):

            delete_exception(selected_id)

            st.success("Exception deleted.")
            st.rerun()

    st.divider()

    st.subheader("Duplicate Record Cleanup")

    st.write(
        "Matches records using title, category and amount. "
        "The oldest record is retained."
    )

    if st.button(
        "Clean Duplicate Records",
        type="primary"
    ):

        deleted_count = clean_duplicates()

        st.success(
            f"Cleanup complete! {deleted_count} duplicate(s) removed."
        )

        st.rerun()


# ==========================================
# 14. CREATE EXCEPTION
# ==========================================

elif page == "Create Exception":

    st.title("Create New Exception")

    st.write(
        "Add a finance issue that needs investigation "
        "or follow-up."
    )

    st.divider()

    with st.form(
        "create_exception_form",
        clear_on_submit=True
    ):

        title = st.text_input(
            "Exception Title",
            placeholder="Example: Missing vendor invoice"
        )

        category = st.selectbox(
            "Category",
            [
                "Missing receipt",
                "Possible duplicate",
                "Approval pending",
                "Budget issue",
                "Invoice mismatch",
                "Other"
            ]
        )

        amount = st.number_input(
            "Amount (₹)",
            min_value=0.0,
            value=0.0,
            step=500.0
        )

        owner = st.text_input(
            "Assigned Owner",
            placeholder="Example: Priya"
        )

        status = st.selectbox(
            "Status",
            ["Open", "Under Review", "Resolved"]
        )

        due_date = st.date_input(
            "Due Date",
            value=date.today() + timedelta(days=7)
        )

        description = st.text_area(
            "Description",
            placeholder="Explain the issue and required action."
        )

        submitted = st.form_submit_button(
            "Create Exception",
            type="primary",
            use_container_width=True
        )

    if submitted:

        if not title.strip():

            st.error("Please enter an exception title.")

        elif not owner.strip():

            st.error("Please enter an assigned owner.")

        else:

            try:

                create_exception(
                    title,
                    category,
                    amount,
                    owner,
                    status,
                    due_date,
                    description
                )

                st.success("Exception saved to Supabase!")
                st.balloons()
                st.rerun()

            except Exception as e:

                st.error("Could not create the exception.")
                st.code(str(e))


# ==========================================
# 15. ACTIVITY LOG
# ==========================================

elif page == "Activity Log":

    st.title("Activity Log")

    st.write(
        "Track actions performed in ClosePilot."
    )

    try:

        activity_data = get_activity()

        if activity_data.empty:

            st.info("No activity recorded yet.")

        else:

            st.dataframe(
                activity_data,
                use_container_width=True,
                hide_index=True
            )

    except Exception as e:

        st.error("Could not load activity.")
        st.code(str(e))


# ==========================================
# 16. REPORTS
# ==========================================

elif page == "Reports":

    st.title("Reports & Exports")

    st.write(
        "Download exception records for finance review."
    )

    st.divider()

    if data.empty:

        st.info("No records available to export.")

    else:

        st.metric(
            "Total Exceptions",
            len(data)
        )

        st.metric(
            "Total Amount",
            f"₹{data['amount'].sum():,.2f}"
        )

        csv = data.to_csv(
            index=False
        ).encode("utf-8")

        st.download_button(
            label="Download Exception Report (CSV)",
            data=csv,
            file_name="closepilot_exception_report.csv",
            mime="text/csv",
            use_container_width=True
        )

        st.subheader("Report Preview")

        st.dataframe(
            data,
            use_container_width=True,
            hide_index=True
        )

    st.divider()

    st.subheader("Import Existing Local Records")

    st.write(
        "Transfer your previous Mac database records "
        "to Supabase. Existing identical records are skipped."
    )

    if st.button("Import My Existing Records"):

        try:

            imported, message = import_local_records()

            st.success(
                f"{imported} record(s) imported. {message}"
            )

            st.rerun()

        except Exception as e:

            st.error("Import failed.")
            st.code(str(e))


# ==========================================
# 17. FOOTER
# ==========================================

st.divider()

st.caption(
    "ClosePilot | Finance Month-End Control Desk | "
    "Version 2.0 | Supabase Database"
)
