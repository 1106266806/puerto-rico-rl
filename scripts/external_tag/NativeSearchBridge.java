import core.AbstractGameState;
import core.AbstractForwardModel;
import core.CoreConstants.GameResult;
import core.actions.AbstractAction;
import core.components.Component;
import core.interfaces.IActionHeuristic;
import games.GameType;
import games.puertorico.PuertoRicoParameters;
import players.mcts.MCTSPlayer;
import players.mcts.MCTSParams;
import players.PlayerConstants;
import players.heuristics.LeaderHeuristic;
import players.mcts.MCTSEnums;
import java.util.ArrayList;
import java.util.List;

/** TAG's unmodified MCTS searches the Python authoritative forward model. */
public final class NativeSearchBridge {
    public interface Callbacks {
        long cloneState(long handle);
        void step(long handle, int action);
        int[] legal(long handle);
        int current(long handle);
        int round(long handle);
        boolean terminal(long handle);
        double score(long handle, int player);
        double tiebreak(long handle, int player);
        int result(long handle, int player);
        double actionValue(long handle, int action);
    }

    public static final class State extends AbstractGameState {
        final Callbacks cb;
        final long handle;
        State(Callbacks cb, long handle) {
            super(new PuertoRicoParameters(), 4);
            reset();
            for (int p = 0; p < 4; p++)
                playerTimer[p] = new utilities.ElapsedCpuChessTimer(600000L, 0, 0, 0, 0);
            getCoreGameParameters().recordEventHistory = false;
            this.cb = cb;
            this.handle = handle;
            refresh();
        }
        void refresh() {
            turnOwner = cb.current(handle);
            roundCounter = cb.round(handle);
            gameStatus = cb.terminal(handle) ? GameResult.GAME_END : GameResult.GAME_ONGOING;
            for (int p = 0; p < 4; p++) {
                int result = cb.result(handle, p);
                playerResults[p] = result == 0 ? GameResult.GAME_ONGOING
                    : result == 1 ? GameResult.WIN_GAME
                    : result == 2 ? GameResult.DRAW_GAME : GameResult.LOSE_GAME;
            }
        }
        @Override protected GameType _getGameType() { return GameType.PuertoRico; }
        @Override protected List<Component> _getAllComponents() { return List.of(); }
        @Override protected AbstractGameState _copy(int player) {
            return new State(cb, cb.cloneState(handle));
        }
        @Override protected double _getHeuristicScore(int player) { return getGameScore(player); }
        @Override public double getGameScore(int player) { return cb.score(handle, player); }
        @Override public double getTiebreak(int player, int level) {
            return cb.tiebreak(handle, player);
        }
        @Override public int getTiebreakLevels() { return 1; }
        @Override protected boolean _equals(Object other) {
            return other instanceof State && ((State)other).handle == handle;
        }
        @Override public int hashCode() { return Long.hashCode(handle); }
    }

    public static final class Action extends AbstractAction {
        final int id;
        Action(int id) { this.id = id; }
        @Override public boolean execute(AbstractGameState raw) {
            State state = (State)raw;
            state.cb.step(state.handle, id);
            state.refresh();
            return true;
        }
        @Override public AbstractAction copy() { return this; }
        @Override public boolean equals(Object other) {
            return other instanceof Action && ((Action)other).id == id;
        }
        @Override public int hashCode() { return id; }
        @Override public String getString(AbstractGameState state) { return "schema3:" + id; }
    }

    public static final class Model extends AbstractForwardModel {
        @Override protected void _setup(AbstractGameState state) {
            throw new UnsupportedOperationException("Only preinitialized Python games are used");
        }
        @Override protected void _next(AbstractGameState state, AbstractAction action) {
            action.execute(state);
        }
        @Override protected void endPlayerTurn(AbstractGameState state) {
            throw new UnsupportedOperationException("Python core controls turns");
        }
        @Override protected List<AbstractAction> _computeAvailableActions(AbstractGameState raw) {
            State state = (State)raw;
            List<AbstractAction> result = new ArrayList<>();
            if (state.isNotTerminal())
                for (int id : state.cb.legal(state.handle)) result.add(new Action(id));
            return result;
        }
    }

    public static final class Heuristic implements IActionHeuristic {
        @Override public double evaluateAction(AbstractAction action, AbstractGameState raw,
                                               List<AbstractAction> context) {
            State state = (State)raw;
            return state.cb.actionValue(state.handle, ((Action)action).id);
        }
    }

    public static int choose(Callbacks cb, long handle, long seed, int iterations, int depth) {
        State state = new State(cb, handle);
        Model model = new Model();
        MCTSParams params = new MCTSParams();
        params.setRandomSeed(seed);
        params.K = 1.0;
        params.rolloutLength = depth;
        params.maxTreeDepth = depth;
        params.budgetType = iterations < 0 ? PlayerConstants.BUDGET_TIME : PlayerConstants.BUDGET_ITERATIONS;
        params.budget = Math.abs(iterations);
        params.breakMS = 0;
        params.information = MCTSEnums.Information.Open_Loop;
        params.treePolicy = MCTSEnums.TreePolicy.UCB_Tuned;
        params.opponentTreePolicy = MCTSEnums.OpponentTreePolicy.OneTree;
        params.selectionPolicy = MCTSEnums.SelectionPolicy.SIMPLE;
        params.rolloutTermination = MCTSEnums.RolloutTermination.EXACT;
        params.progressiveWideningConstant = 2.0;
        params.progressiveWideningExponent = 0.2;
        params.maintainMasterState = false;
        params.heuristic = new LeaderHeuristic();
        params.actionHeuristic = new Heuristic();
        MCTSPlayer player = new MCTSPlayer(params);
        player.setForwardModel(model);
        player.setPlayerID(state.getCurrentPlayer());
        player.initializePlayer(state);
        return ((Action)player.getAction(state, model.computeAvailableActions(state))).id;
    }
}
