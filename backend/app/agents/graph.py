"""Compiled LangGraph StateGraph wiring the 12 profit analysis workflow nodes."""

from langgraph.graph import END, START, StateGraph

from app.agents.nodes import WorkflowNodes
from app.agents.state import QueryAgentState
from app.config import Settings
from app.models.schemas import ChatResponse
from app.services.token_tracker import StageTimer, TokenTracker


class ProfitAnalysisWorkflow:
    """Orchestrates end-to-end query execution through LangGraph."""

    def __init__(
        self,
        settings: Settings,
        nodes: WorkflowNodes,
        *,
        embedding_provider: str = "",
        embedding_model: str = "",
    ) -> None:
        self._settings = settings
        self._nodes = nodes
        self._embedding_provider = embedding_provider or settings.embedding_provider
        self._embedding_model = embedding_model or settings.embedding_model_name
        self._graph = self._compile_graph()

    @staticmethod
    def _route_after_planning(state: QueryAgentState) -> str:
        plan = state["execution_plan"]
        if plan.skip_to_clarification:
            return "clarification"
        return "proceed"

    @staticmethod
    def _route_after_result_validation(state: QueryAgentState) -> str:
        plan = state["execution_plan"]
        if plan.run_llm_explanation:
            return "use_llm"
        return "skip_llm"

    def _compile_graph(self):
        graph = StateGraph(QueryAgentState)

        graph.add_node("query_input", self._nodes.query_input)
        graph.add_node("intent_classification", self._nodes.intent_classification)
        graph.add_node("query_parsing", self._nodes.query_parsing)
        graph.add_node("query_validation", self._nodes.query_validation)
        graph.add_node("query_planning", self._nodes.query_planning)
        graph.add_node("retrieval", self._nodes.retrieval)
        graph.add_node("metadata_filtering", self._nodes.metadata_filtering)
        graph.add_node("calculation", self._nodes.calculation)
        graph.add_node("result_validation", self._nodes.result_validation)
        graph.add_node("llm_response_generation", self._nodes.llm_response_generation)
        graph.add_node("source_attribution", self._nodes.source_attribution)
        graph.add_node("final_response", self._nodes.final_response)

        graph.add_edge(START, "query_input")
        graph.add_edge("query_input", "intent_classification")
        graph.add_edge("intent_classification", "query_parsing")
        graph.add_edge("query_parsing", "query_validation")
        graph.add_edge("query_validation", "query_planning")

        graph.add_conditional_edges(
            "query_planning",
            self._route_after_planning,
            {
                "clarification": "source_attribution",
                "proceed": "retrieval",
            },
        )

        graph.add_edge("retrieval", "metadata_filtering")
        graph.add_edge("metadata_filtering", "calculation")
        graph.add_edge("calculation", "result_validation")

        graph.add_conditional_edges(
            "result_validation",
            self._route_after_result_validation,
            {
                "use_llm": "llm_response_generation",
                "skip_llm": "source_attribution",
            },
        )

        graph.add_edge("llm_response_generation", "source_attribution")
        graph.add_edge("source_attribution", "final_response")
        graph.add_edge("final_response", END)

        return graph.compile()

    def run(
        self,
        *,
        query: str,
        session_id: str = "default",
        include_retrieval_trace: bool = True,
    ) -> ChatResponse:
        """Execute a natural-language query through the compiled LangGraph workflow."""
        initial_state: QueryAgentState = {
            "session_id": session_id,
            "raw_query": query,
            "include_retrieval_trace": include_retrieval_trace,
            "timer": StageTimer(),
            "token_tracker": TokenTracker(
                groq_model=self._settings.groq_model,
                embedding_provider=self._embedding_provider,
                embedding_model=self._embedding_model,
            ),
        }
        result_state = self._graph.invoke(initial_state)
        return result_state["chat_response"]
