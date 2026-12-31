# courses.py - router
# GET /courses - listan över alla kurser
# Kod: Engelska
# Kommentarer: Svenska

from fastapi import APIRouter, Depends

from kms.api.dependencies import CourseTagsDep, require_api_key
from kms.api.schemas import CoursesResponse

# API låset som används för varje endpoint i filen
router = APIRouter(dependencies=[Depends(require_api_key)])


@router.get("/courses")
def courses_endpoint(course_tags: CourseTagsDep) -> CoursesResponse:
    """
    Lists every course tag that exists in Postgres and sorts them.
    The page fills its course picker from here.
    """
    return CoursesResponse(courses=course_tags)
