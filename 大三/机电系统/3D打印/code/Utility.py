"""课程示例中的通用工具。"""
import math


def _makeListLinear(inList, outList):
    for item in inList:
        if isinstance(item, (list, tuple)):
            _makeListLinear(item, outList)
        else:
            outList.append(item)


def makeListLinear(lists):
    result = []
    _makeListLinear(lists, result)
    return result


def degToRad(angle):
    return math.radians(angle)


def radToDeg(angle):
    return math.degrees(angle)
